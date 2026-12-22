"""User tracking, logger forwarding and owner commands."""
import asyncio, html, re, sqlite3, time
from telegram.error import Forbidden, RetryAfter, TelegramError
from telegram.ext import CommandHandler, MessageHandler, filters
from config import OWNER_ID, LOGGER_CHANNEL_ID, DATA_DIR, DB_PATH
import core

TOKEN = re.compile(r"\d{6,}:[A-Za-z0-9_-]{30,}")
NOTICE = ("🔒 Privacy: सेवा की सुरक्षा के लिए आपके bot को भेजे message Owner देख सकता है। "
          "Password या token chat में न भेजें।")
cancel = asyncio.Event()

async def safe(call):
    try:
        return await call
    except TelegramError as e:
        print("notify:", e)

async def track(update, ctx):
    u, m = update.effective_user, update.message
    if not u or not m or u.id == OWNER_ID:
        if u and m:
            core.db.user(u.id, u.username or "", u.first_name or "")
        return
    new = core.db.user(u.id, u.username or "", u.first_name or "")
    who = (f"👤 {html.escape(u.first_name or '')} @{u.username or '-'}\n🆔 <code>{u.id}</code>")
    if new:
        for chat in {OWNER_ID, LOGGER_CHANNEL_ID or OWNER_ID}:
            await safe(ctx.bot.send_message(chat, "🆕 नया user\n" + who, parse_mode="HTML"))
        await safe(m.reply_text(NOTICE))
    chat = LOGGER_CHANNEL_ID or OWNER_ID
    kind = next((k for k in ("text", "photo", "video", "animation", "document", "audio", "voice",
                             "sticker", "contact", "location") if getattr(m, k, None)), "other")
    head = await safe(ctx.bot.send_message(
        chat, f"{who}\n📨 {kind} • {m.date:%d-%m-%Y %H:%M} UTC", parse_mode="HTML"))
    if not head:
        return
    # project files and tokens may hold secrets: never copy them to the logger
    name = (m.document.file_name or "").lower() if m.document else ""
    if name.endswith((".py", ".zip", ".env")) or TOKEN.search(m.text or m.caption or ""):
        await safe(ctx.bot.send_message(chat, f"🙈 Secret वाली content छिपाई गई {name}",
                                        reply_to_message_id=head.message_id))
    else:
        await safe(m.copy(chat, reply_to_message_id=head.message_id))

async def send_all(bot, src, ids):
    ok = blocked = failed = 0
    status = await bot.send_message(OWNER_ID, f"📢 Broadcast शुरू: {len(ids)} users\nरोकने के लिए /cancel")
    for n, uid in enumerate(ids, 1):
        if cancel.is_set():
            break
        for attempt in (1, 2):
            try:
                await src.copy(uid, reply_markup=src.reply_markup)
                ok += 1
            except RetryAfter as e:
                if attempt == 1:
                    wait = e.retry_after
                    await asyncio.sleep(getattr(wait, "total_seconds", lambda: wait)() + 1)
                    continue
                failed += 1
            except Forbidden:
                blocked += 1
            except TelegramError:
                failed += 1
            break
        if n % 25 == 0:
            await safe(status.edit_text(f"📢 {n}/{len(ids)}"))
        await asyncio.sleep(0.06)
    await bot.send_message(OWNER_ID, f"📊 Report\nTotal: {len(ids)}\n✅ {ok}\n🚫 Blocked: {blocked}\n❌ Failed: {failed}"
                           + ("\n⏹ Cancel किया गया" if cancel.is_set() else ""))

async def owner(update, ctx):
    m = update.message
    cmd = m.text.split()[0][1:].split("@")[0]
    if cmd == "users":
        rows = core.db.all_users()
        text = "\n".join(f"{r['user_id']} @{r['username'] or '-'} 📦{r['n']}{' ⛔' if r['suspended'] else ''}"
                         for r in rows[:60])
        await m.reply_text(f"👥 Total users: {len(rows)}\n{text}"[:4000])
    elif cmd in ("ban", "unban"):
        if not ctx.args or not ctx.args[0].isdigit() or int(ctx.args[0]) == OWNER_ID:
            return await m.reply_text(f"/{cmd} USER_ID")
        uid = int(ctx.args[0])
        found = core.db.suspend(uid, cmd == "ban")
        if found and cmd == "ban":
            for p in core.db.list_projects(uid):
                try:
                    await asyncio.to_thread(core.control, uid, p["project_id"], "stop")
                except Exception as e:
                    print("ban stop:", e)
        await m.reply_text("✅ हो गया" if found else "User नहीं मिला")
    elif cmd == "broadcast":
        if not m.reply_to_message:
            return await m.reply_text("जो भेजना है उस message को reply करके /broadcast लिखें।")
        cancel.clear()
        ids = [r["user_id"] for r in core.db.all_users() if r["user_id"] != OWNER_ID and not r["suspended"]]
        ctx.application.create_task(send_all(ctx.bot, m.reply_to_message, ids))
    elif cmd == "cancel":
        cancel.set()
        await m.reply_text("⏹ Broadcast रोका जा रहा है")
    elif cmd == "backup":
        folder = DATA_DIR / "backups"
        folder.mkdir(exist_ok=True)
        path = folder / f"db-{int(time.time())}.sqlite3"
        src, dst = sqlite3.connect(DB_PATH), sqlite3.connect(path)
        with dst:
            src.backup(dst)
        src.close(); dst.close()
        for old in sorted(folder.glob("db-*.sqlite3"))[:-7]:
            old.unlink()
        await m.reply_document(path.open("rb"), filename=path.name)

def register(app):
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE, track), group=-1)
    app.add_handler(CommandHandler(["users", "ban", "unban", "broadcast", "cancel", "backup"], owner,
                                   filters=filters.User(OWNER_ID)))
