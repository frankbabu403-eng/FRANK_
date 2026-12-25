import asyncio, html, re, tempfile, time
from pathlib import Path
import httpx
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M, WebAppInfo
from telegram.ext import CommandHandler, CallbackQueryHandler, ApplicationHandlerStop
from config import *
import config
import core
import scanner

STEPS = ["Files check", "Variables load", "Server तैयार", "Requirements install", "Bot start", "Online check"]
BUSY = set()


def missing_keys(uid, pid):
    """Required env keys that the user has not saved yet."""
    roots = [DATA_DIR / "projects" / pid, RUNNER_DATA / str(uid) / pid]
    d = next((r for r in roots if r.is_dir()), None)
    have = set(core.db.list_env_full(uid, None)) | set(core.db.list_env_full(uid, pid))
    return [k for k in scanner.scan(d)["required"] if k not in have] if d else []


def add_package(pid, name):
    p = core.db.get_project(pid)
    d = DATA_DIR / "projects" / pid
    if not p or not d.is_dir():
        return False
    base = (d / p["main_file"]).parent
    if p["main_file"].endswith("/__main__.py"):
        base = base.parent
    req = base / "requirements.txt"
    old = req.read_text(errors="ignore") if req.is_file() else ""
    if name in old.split():
        return False
    req.write_text(old.rstrip() + "\n" + name + "\n")
    return True


def card(n, secs):
    bar = "🟩" * n + "⬜" * (6 - n)
    rows = [f"{'✅' if i < n else '⏳' if i == n else '▫️'} {i+1}. {s}" for i, s in enumerate(STEPS)]
    return f"🚀 <b>DEPLOYING</b>\n{bar}  {n}/6\n\n" + "\n".join(rows) + f"\n\n⏱ {secs} सेकंड"


async def deploy(msg, uid, pid, action, tries=0):
    from main import project_kb
    if pid in BUSY:
        return
    BUSY.add(pid)
    try:
        m = await msg.reply_text(card(0, 0), parse_mode="HTML")
        for n in (1, 2):
            await asyncio.sleep(0.7)
            await m.edit_text(card(n, n), parse_mode="HTML")
        began = time.time()
        st = await asyncio.to_thread(core.control, uid, pid, action)
        n, shown = 3, None
        while st == "deploying" and time.time() - began < 900:
            secs = int(time.time() - began)
            n = min(5, 3 + secs // 5)
            if (n, secs // 4) != shown:
                shown = (n, secs // 4)
                try: await m.edit_text(card(n, secs), parse_mode="HTML")
                except Exception: pass
            await asyncio.sleep(2)
            st = (await asyncio.to_thread(core.runner.status, uid, pid))["status"]
        core.db.set_status(pid, st)
        if st == "running":
            await m.edit_text("🎉 <b>आपका बॉट ONLINE हो गया!</b>\n" + "🟩" * 6 + "  6/6", parse_mode="HTML", reply_markup=project_kb(pid))
            core.log(f"🟢 Online: {pid} (user {uid})")
        else:
            logs = (await asyncio.to_thread(core.runner.logs, uid, pid)).get("logs", "")[-1500:]
            pkg = re.search(r"No module named '(\w+)", logs)
            if pkg and pkg[1] in scanner.PKG and tries < 3 and add_package(pid, scanner.PKG[pkg[1]]):
                BUSY.discard(pid)
                await m.edit_text(f"📦 {scanner.PKG[pkg[1]]} जोड़कर दोबारा start हो रहा है…")
                return await deploy(msg, uid, pid, "restart", tries + 1)
            need = missing_keys(uid, pid)
            hint = f"\n\nये variables डालें:\n<code>/env {pid}\n" + "\n".join(k + "=" for k in need) + "</code>" if need else ""
            await m.edit_text(f"❌ <b>Status: {st}</b>\n<pre>{html.escape(logs)}</pre>{hint}", parse_mode="HTML", reply_markup=project_kb(pid))
    except Exception as e:
        await msg.reply_text(f"❌ {e}")
    finally:
        BUSY.discard(pid)


async def on_start(update, ctx):
    q = update.callback_query
    await q.answer()
    action, pid = q.data.split(":", 1)
    p = core.db.get_project(pid)
    if p and p["user_id"] == q.from_user.id and core.allowed(q.from_user.id):
        ctx.application.create_task(deploy(q.message, q.from_user.id, pid, action))
    raise ApplicationHandlerStop


async def commands(update, ctx):
    m, u = update.effective_message, update.effective_user
    cmd = m.text.split()[0][1:].split("@")[0].lower()
    core.db.user(u.id, u.username or "", u.first_name or "")
    owner = u.id == OWNER_ID
    if cmd == "app":
        link = f"https://t.me/{ctx.bot.username}?start=app"
        rows = [[B("📤 Forward / Share", url=f"https://t.me/share/url?url={link}")]]
        if config.MINI_APP_URL and m.chat.type == "private":
            rows.insert(0, [B("🌈 Open Mini App", web_app=WebAppInfo(config.MINI_APP_URL))])
        await m.reply_text(f"🔗 Mini App link:\n{link}", reply_markup=M(rows))
    elif cmd == "setsticker" and owner:
        v = m.reply_to_message and m.reply_to_message.sticker
        if v: core.db.set_setting("sticker", v.file_id)
        await m.reply_text("✅ Sticker सेव हो गया।" if v else "किसी sticker पर reply करके /setsticker भेजें।")
    elif cmd in ("setlogger", "removelogger", "setwelcome") and owner:
        if cmd == "setwelcome":
            v = m.reply_to_message and m.reply_to_message.video
            if v: core.db.set_setting("welcome_video", v.file_id)
            await m.reply_text("✅ Welcome video सेव हो गया।" if v else "किसी video पर reply करके /setwelcome भेजें।")
        else:
            core.db.set_setting("logger", m.chat_id if cmd == "setlogger" else "")
            await m.reply_text("✅ Logger यहीं set हो गया (हमेशा के लिए)।" if cmd == "setlogger" else "✅ Logger हटा दिया।")
    elif not core.allowed(u.id):
        await m.reply_text("⛔ Access नहीं है।")
    elif cmd == "env":
        lines = m.text.split("\n")
        head = lines[0].split()
        p = core.db.get_project(head[1]) if len(head) > 1 else None
        if not p or p["user_id"] != u.id:
            await m.reply_text("ऐसे भेजें:\n/env PROJECT_ID\nBOT_TOKEN=...\nAPI_ID=...")
        else:
            saved = 0
            for line in lines[1:]:
                k, eq, v = line.partition("=")
                if eq and k.strip() and v.strip():
                    core.db.set_env(u.id, k, v.strip(), p["project_id"]); saved += 1
            if saved:
                try: await m.delete()
                except Exception: pass
            need = missing_keys(u.id, p["project_id"])
            await ctx.bot.send_message(m.chat_id, f"✅ {saved} variables सेव। बाकी: {', '.join(need) or 'कुछ नहीं'}\nRestart दबाएँ।")
    elif cmd == "repo":
        a = m.text.split()[1:]
        g = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?", a[0]) if a else None
        if not g:
            await m.reply_text("ऐसे भेजें: /repo https://github.com/name/repo [branch]")
        else:
            ref = f"refs/heads/{a[1]}" if len(a) > 1 else "HEAD"
            await m.reply_text("📥 Repo download हो रहा है…")
            try:
                pid = await asyncio.to_thread(core.add_repo, u.id, *g.groups(), ref)
                from main import project_kb
                need = missing_keys(u.id, pid)
                await m.reply_text(f"✅ Repo तैयार: {pid}\nज़रूरी variables: {', '.join(need) or 'कोई नहीं'}\nभेजें: /env {pid} (अगली लाइनों में KEY=VALUE)", reply_markup=project_kb(pid))
            except Exception as e:
                await m.reply_text(f"❌ {e}")
    raise ApplicationHandlerStop


async def extra(update, ctx):
    q = update.callback_query
    await q.answer()
    _, kind, *rest = q.data.split(":")
    pid = rest[0] if rest else "PROJECT_ID"
    link = f"https://t.me/{ctx.bot.username}?start=app"
    text = {
        "repo": "🐙 भेजें:\n/repo https://github.com/name/repo",
        "music": "🎵 Music bot की ZIP या repo भेजें (main.py + requirements.txt)। ffmpeg server पर है। ज़रूरी variables अपने-आप पूछे जाएँगे।",
        "env": f"🔐 एक साथ paste करें:\n\n/env {pid}\nBOT_TOKEN=\nAPI_ID=\nAPI_HASH=",
        "link": f"🔗 {link}",
        "id": f"🆔 User ID: {q.from_user.id}\nChat ID: {q.message.chat.id}",
    }.get(kind, "❓")
    await q.message.reply_text(text)
    raise ApplicationHandlerStop


def register(app):
    app.add_handler(CallbackQueryHandler(extra, pattern=r"^x:"), group=-1)
    app.add_handler(CommandHandler(["app", "setsticker", "setlogger", "removelogger", "setwelcome", "env", "repo"], commands), group=-1)
    app.add_handler(CallbackQueryHandler(on_start, pattern=r"^(start|restart):"), group=-1)
