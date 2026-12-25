import asyncio
import html
import logging
import shutil
import tempfile
from pathlib import Path

from telegram import (
    Update,
    InlineKeyboardButton as B,
    InlineKeyboardMarkup as M,
    ReplyKeyboardMarkup,
    KeyboardButton as K,
    WebAppInfo,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

from config import *
import config
import core
import ui

ui.install()  # har card table-border + small caps

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

ICON = {
    "running": "🟢",
    "crashed": "🔴",
    "stopped": "⚪",
    "finished": "🔵",
    "unknown": "🟡",
    "uploaded": "📦",
}


def btn(text, data=None, **kw):
    a = (data or "").split(":")[0]
    style = ("danger" if a in ("stop", "ask", "delete", "envdel") else
             "success" if a in ("start", "upload", "envadd") else "primary")
    return B(text, callback_data=data, api_kwargs={"style": style}, **kw)


def home_kb(uid=None):
    rows = []
    if config.MINI_APP_URL:
        rows.append([B("🌈 Open Premium Mini App", web_app=WebAppInfo(config.MINI_APP_URL), api_kwargs={"style": "success"})])
    def x(t, d, style):
        return B(t, callback_data=d, api_kwargs={"style": style})
    rows += [
        [x("🚀 START HOSTING", "upload", "success")],
        [x("📂 MY PROJECTS", "projects", "primary"), x("📊 DASHBOARD", "stats", "primary")],
        [x("🐙 GITHUB REPO", "x:repo", "success"), x("🎵 MUSIC BOT", "x:music", "success")],
        [x("⚙️ VARIABLES", "envmenu", "primary"), x("📖 GUIDE", "guide", "primary")],
        [x("🔗 MINI APP LINK", "x:link", "success"), x("🆔 MY ID", "x:id", "primary")],
        [x("🩺 SERVER CHECK", "health", "primary"), x("💎 PREMIUM", "premium", "success")],
        [x("🆘 SUPPORT", "support", "danger")] + ([B("👨‍💻 DEVELOPER", url=f"https://t.me/{OWNER_USERNAME}", api_kwargs={"style": "danger"})] if OWNER_USERNAME else []),
    ]
    if uid == OWNER_ID:
        rows.append([x("📢 BROADCAST", "broadcast", "danger"), x("👑 ADMIN PANEL", "admin", "danger")])
    return M(rows)


def bottom_kb():
    def k(text, style):
        return K(text, api_kwargs={"style": style})
    return ReplyKeyboardMarkup(
        [
            [k("🚀 Host Project", "success")],
            [k("📂 My Projects", "primary"), k("📊 Dashboard", "primary")],
            [k("🌈 Mini App", "success"), k("⚙️ Variables", "primary")],
            [k("💎 Premium", "success"), k("📖 Guide", "primary")],
            [k("🩺 Server Check", "primary"), k("✨ Menu", "success")],
            [k("🆘 Support", "danger")],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def project_kb(pid):
    on = (core.db.get_project(pid) or {}).get("status") in ("running", "deploying")
    first = [btn("⏹ STOP", f"stop:{pid}"), btn("🔄 RESTART", f"restart:{pid}")] if on else [btn("▶️ START", f"start:{pid}")]
    return M([first,
              [btn("📋 LIVE LOGS", f"logs:{pid}"), btn("📊 STATUS", f"status:{pid}")],
              [btn("⚙️ SETTINGS", f"psettings:{pid}"), btn("🗑 DELETE", f"ask:{pid}")],
              [btn("🔐 VARIABLES", f"x:env:{pid}"), btn("🔙 BACK", "projects")]])


def psettings_kb(pid):
    return M(
        [
            [btn("✏️ Rename", f"rename:{pid}"), btn("🔐 Env Vars", f"penv:{pid}")],
            [btn("📋 Logs", f"logs:{pid}"), btn("🔙 Back", f"open:{pid}")],
        ]
    )


WELCOME = """👑 <b>WELCOME TO FRANK PREMIUM HOSTING</b> ❤️

🚀 <b>Your Personal Python Bot Hosting Platform!</b>

अब अपना Telegram Bot होस्ट करना हुआ बेहद आसान!

✨ Upload Your Python Files
⚡ Start Your Bot Instantly
🛑 Stop & Restart Anytime
📊 Monitor Your Hosting
📁 Manage Your Projects
🔐 Secure Personal Dashboard
🔑 Environment Variables Manager
💎 Free & Premium Plans

💎 <b>Fast • Secure • Reliable • Multi-User Ready</b>

हर यूजर को अपना अलग Hosting Dashboard मिलेगा।
"""

GUIDE = f"""📖 <b>FRANK HOSTING — HOW TO USE</b>

<b>1️⃣ Upload</b>
• .py या .zip फाइल भेजें
• ZIP में main.py / bot.py होना चाहिए
• requirements.txt support है

<b>2️⃣ Start</b>
• Project card से ▶️ START दबाएँ
• Status 🟢 Running दिखेगा

<b>3️⃣ Manage</b>
• ⏹ STOP / 🔄 RESTART
• 📋 LIVE LOGS देखें
• ⚙️ Settings से Rename / Env Vars

<b>4️⃣ Limits</b>
• Free: {FREE_MAX_PROJECTS} projects
• Premium: {PREMIUM_MAX_PROJECTS} projects

<b>5️⃣ Commands</b>
/repo GitHub-link • /env PROJECT_ID • /app
"""

PREMIUM_TEXT = f"""💎 <b>PREMIUM FEATURES</b>

<b>FREE PLAN</b>
• Projects: {FREE_MAX_PROJECTS}
• Upload: {FREE_MAX_UPLOAD_MB} MB
• Basic monitoring
• Standard support

<b>PREMIUM PLAN</b>
• Projects: {PREMIUM_MAX_PROJECTS}
• Upload: {PREMIUM_MAX_UPLOAD_MB} MB
• Priority deployment
• Advanced monitoring
• More storage

Admin ही plan upgrade कर सकता है।
Payment integration optional है — बिना verified payment के premium मत लगाएँ।
"""


async def gate(bot, uid):
    if not CHANNEL_ID:
        return True
    try:
        st = (await bot.get_chat_member(CHANNEL_ID, uid)).status
        return st in ("member", "administrator", "creator", "owner")
    except Exception:
        return False


async def show(action, uid, msg, bot, ctx=None):
    if not core.allowed(uid):
        return await msg.reply_text(
            "⛔ <b>Hosting access उपलब्ध नहीं है।</b>\n\n"
            "Local mode में सिर्फ Owner execute कर सकता है।\n"
            "Multi-user के लिए <code>RUNNER_MODE=remote</code> + Docker Runner configure करें।",
            parse_mode="HTML",
        )
    if uid != OWNER_ID and not await gate(bot, uid):
        return await msg.reply_text(
            "🔐 पहले हमारे channel को join करें।",
            reply_markup=M([[B("📢 Join Channel", url=CHANNEL_URL or SUPPORT_URL)]]),
            parse_mode="HTML",
        )

    # ── Projects list ──
    if action == "projects":
        items = await asyncio.to_thread(core.projects, uid)
        rows = [
            [btn(f"{ICON.get(p['status'], '⚪')} {p['name'][:40]}", f"open:{p['project_id']}")]
            for p in items
        ]
        rows.append([btn("➕ Upload New Project", "upload")])
        rows.append([btn("🏠 Home", "home")])
        running = sum(1 for p in items if p["status"] == "running")
        text = (
            f"📂 <b>MY PROJECTS</b>\n\n"
            f"📦 Total: <b>{len(items)}</b> / {core.max_projects_for(uid)}\n"
            f"🟢 Running: <b>{running}</b>\n"
            f"🔴 Stopped: <b>{len(items) - running}</b>\n\n"
            "नीचे से project चुनें:"
        )
        return await msg.reply_text(text, reply_markup=M(rows), parse_mode="HTML")

    # ── Upload prompt ──
    if action == "upload":
        plan = core.db.get_plan(uid)
        limit = PREMIUM_MAX_UPLOAD_MB if plan == PLAN_PREMIUM else FREE_MAX_UPLOAD_MB
        return await msg.reply_text(
            f"📤 <b>अपनी .py या .zip file भेजें</b>\n\n"
            f"• Max size: <b>{min(limit, MAX_UPLOAD_MB)} MB</b>\n"
            f"• Max projects: <b>{core.max_projects_for(uid)}</b>\n"
            f"• Plan: <b>{plan.upper()}</b>\n"
            f"• ZIP में main.py / bot.py + requirements.txt हो सकता है\n\n"
            "फाइल भेजने के बाद project automatically create हो जाएगा।",
            parse_mode="HTML",
        )

    # ── Health ──
    if action == "health":
        try:
            out = await asyncio.to_thread(core.health)
        except Exception as e:
            out = f"❌ {str(e)[:700]}"
        return await msg.reply_text(out, parse_mode="HTML")

    # ── Dashboard ──
    if action == "stats":
        s = core.db.stats()
        own = core.db.count_projects(uid)
        plan = core.db.get_plan(uid)
        u = core.db.get_user(uid) or {}
        items = await asyncio.to_thread(core.projects, uid)
        running = sum(1 for p in items if p["status"] == "running")
        text = (
            f"👑 <b>YOUR HOSTING DASHBOARD</b>\n\n"
            f"👤 User: <b>{html.escape(str(u.get('first_name') or 'User'))}</b>\n"
            f"🆔 Telegram ID: <code>{uid}</code>\n\n"
            f"📦 Total Projects: <b>{own}</b> / {core.max_projects_for(uid)}\n"
            f"🟢 Running: <b>{running}</b>\n"
            f"🔴 Stopped: <b>{own - running}</b>\n\n"
            f"💎 Plan: <b>{plan.upper()}</b>\n\n"
            f"🌐 Global\n"
            f"👥 Users: {s['users']} · 📦 Projects: {s['projects']} · 🟢 Running: {s['running']}"
        )
        return await msg.reply_text(
            text,
            reply_markup=M(
                [
                    [btn("📂 MY FILES", "projects"), btn("🚀 MY HOSTING", "upload")],
                    [btn("⚙️ ACCOUNT SETTINGS", "settings"), btn("🔔 NOTIFICATIONS", "notifs")],
                    [btn("🏠 Home", "home")],
                ]
            ),
            parse_mode="HTML",
        )

    # ── Guide ──
    if action == "guide":
        return await msg.reply_text(
            GUIDE, reply_markup=M([[btn("🏠 Home", "home")]]), parse_mode="HTML"
        )

    # ── Premium ──
    if action == "premium":
        return await msg.reply_text(
            PREMIUM_TEXT,
            reply_markup=M([[btn("🏠 Home", "home"), btn("📊 Dashboard", "stats")]]),
            parse_mode="HTML",
        )

    # ── Support ──
    if action == "support":
        return await msg.reply_text(
            "🆘 <b>SUPPORT</b>\n\nमदद के लिए नीचे बटन दबाएँ।",
            reply_markup=M(
                [
                    [B("Open Support", url=SUPPORT_URL)],
                    *([[B("Developer", url=f"https://t.me/{OWNER_USERNAME}")]] if OWNER_USERNAME else []),
                    [btn("🏠 Home", "home")],
                ]
            ),
            parse_mode="HTML",
        )

    # ── Settings ──
    if action == "settings":
        plan = core.db.get_plan(uid)
        return await msg.reply_text(
            f"⚙️ <b>ACCOUNT SETTINGS</b>\n\n"
            f"🆔 ID: <code>{uid}</code>\n"
            f"💎 Plan: <b>{plan.upper()}</b>\n"
            f"📦 Projects limit: {core.max_projects_for(uid)}\n",
            reply_markup=M(
                [
                    [btn("🔐 My Env Variables", "envmenu")],
                    [btn("🔔 Notifications", "notifs")],
                    [btn("🏠 Home", "home")],
                ]
            ),
            parse_mode="HTML",
        )

    # ── Notifications ──
    if action == "notifs":
        notes = core.db.list_notifications(uid, 10)
        if not notes:
            text = "🔔 <b>No notifications yet.</b>"
        else:
            lines = []
            for n in notes:
                lines.append(f"{'📩' if not n['read'] else '✅'} <b>{html.escape(str(n['title']))}</b>\n{html.escape(str(n['body'][:120]))}")
            text = "🔔 <b>NOTIFICATIONS</b>\n\n" + "\n\n".join(lines)
            core.db.mark_notifications_read(uid)
        return await msg.reply_text(
            text, reply_markup=M([[btn("🏠 Home", "home")]]), parse_mode="HTML"
        )

    # ── Env menu ──
    if action == "envmenu":
        envs = core.db.list_env(uid, None)
        rows = [[btn(f"🔑 {e['key']}", f"envview:{e['id']}")] for e in envs[:15]]
        rows.append([btn("➕ ADD VARIABLE", "envadd")])
        rows.append([btn("🏠 Home", "home")])
        text = (
            "🔐 <b>ENVIRONMENT VARIABLES</b>\n\n"
            "Global variables (all projects).\n"
            "Values encrypted at rest.\n\n"
            f"Total: <b>{len(envs)}</b>"
        )
        return await msg.reply_text(text, reply_markup=M(rows), parse_mode="HTML")

    # ── Admin ──
    if action == "admin":
        if uid != OWNER_ID:
            return await msg.reply_text("⛔ Owner only", parse_mode="HTML")
        s = core.db.stats()
        return await msg.reply_text(
            f"👑 <b>ADMIN CONTROL PANEL</b>\n\n"
            f"👥 Users: <b>{s['users']}</b>\n"
            f"📦 Projects: <b>{s['projects']}</b>\n"
            f"🟢 Running: <b>{s['running']}</b>\n"
            f"💎 Premium: <b>{s['premium']}</b>\n"
            f"🚫 Suspended: <b>{s['suspended']}</b>\n",
            reply_markup=M(
                [
                    [btn("👥 ALL USERS", "admin_users"), btn("📊 GLOBAL STATS", "admin_stats")],
                    [btn("🟢 RUNNING", "admin_running"), btn("🔴 STOPPED", "admin_stopped")],
                    [btn("📢 BROADCAST", "broadcast"), btn("💎 MANAGE PLANS", "admin_plans")],
                    [btn("🏠 Home", "home")],
                ]
            ),
            parse_mode="HTML",
        )

    if action == "admin_stats" and uid == OWNER_ID:
        s = core.db.stats()
        return await msg.reply_text(
            f"📊 <b>GLOBAL STATISTICS</b>\n\n"
            f"Users: {s['users']}\nProjects: {s['projects']}\n"
            f"Running: {s['running']}\nPremium: {s['premium']}\nSuspended: {s['suspended']}",
            reply_markup=M([[btn("🔙 Admin", "admin")]]),
            parse_mode="HTML",
        )

    if action == "admin_users" and uid == OWNER_ID:
        users = core.db.users()[:30]
        lines = [
            f"{'🚫' if u['suspended'] else '✅'} <code>{u['user_id']}</code> "
            f"@{html.escape(str(u['username'] or '—'))} · {u['plan']}"
            for u in users
        ]
        text = "👥 <b>USERS</b> (latest 30)\n\n" + ("\n".join(lines) or "No users")
        text += "\n\nBan: /ban USER_ID\nUnban: /unban USER_ID\nPremium: /setplan USER_ID premium"
        return await msg.reply_text(
            text, reply_markup=M([[btn("🔙 Admin", "admin")]]), parse_mode="HTML"
        )

    if action == "admin_running" and uid == OWNER_ID:
        items = [p for p in core.db.all_projects() if p["status"] == "running"]
        lines = [f"🟢 {html.escape(str(p['name'][:30]))} · u={p['user_id']} · {p['project_id']}" for p in items[:25]]
        return await msg.reply_text(
            "🟢 <b>RUNNING PROJECTS</b>\n\n" + ("\n".join(lines) or "None"),
            reply_markup=M([[btn("🔙 Admin", "admin")]]),
            parse_mode="HTML",
        )

    if action == "admin_stopped" and uid == OWNER_ID:
        items = [p for p in core.db.all_projects() if p["status"] != "running"]
        lines = [f"⚪ {html.escape(str(p['name'][:30]))} · {p['status']} · {p['project_id']}" for p in items[:25]]
        return await msg.reply_text(
            "🔴 <b>STOPPED / OTHER</b>\n\n" + ("\n".join(lines) or "None"),
            reply_markup=M([[btn("🔙 Admin", "admin")]]),
            parse_mode="HTML",
        )

    if action == "admin_plans" and uid == OWNER_ID:
        return await msg.reply_text(
            f"💎 <b>PLAN LIMITS</b>\n\n"
            f"Free: {FREE_MAX_PROJECTS} projects, {FREE_MAX_UPLOAD_MB} MB\n"
            f"Premium: {PREMIUM_MAX_PROJECTS} projects, {PREMIUM_MAX_UPLOAD_MB} MB\n\n"
            "Change user plan:\n<code>/setplan USER_ID premium</code>\n"
            "<code>/setplan USER_ID free</code>",
            reply_markup=M([[btn("🔙 Admin", "admin")]]),
            parse_mode="HTML",
        )

    # Default home
    return await msg.reply_text(
        WELCOME + "\n👇 नीचे से option चुनें:"
        + ("\n\n🔒 आपकी hosting activity admin log में जाती है।" if core.db.setting("logger") or LOGGER_CHANNEL_ID else ""),
        reply_markup=home_kb(uid),
        parse_mode="HTML",
    )


async def command(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = update.message.text or ""
    name = text.split()[0][1:].split("@")[0].lower()
    uid = update.effective_user.id
    core.db.user(
        uid,
        update.effective_user.username or "",
        update.effective_user.first_name or "",
    )
    args = text.split()[1:]

    if name == "start":
        video = core.db.setting("welcome_video")
        sticker = core.db.setting("sticker")
        if sticker:
            await update.message.reply_sticker(sticker)
        if video:
            await update.message.reply_video(video)
        await update.message.reply_text("💎✨ नीचे premium buttons तैयार हैं 👇", reply_markup=bottom_kb())
        return await show("home", uid, update.message, ctx.bot, ctx)

    if name == "broadcast":
        if uid != OWNER_ID:
            return await update.message.reply_text("Owner only.")
        ctx.user_data["broadcast_wait"] = True
        return await update.message.reply_text(
            "📢 अब message भेजें जिसे सभी users तक broadcast करना है।\nCancel: /cancel"
        )

    if name == "cancel":
        ctx.user_data.pop("broadcast_wait", None)
        ctx.user_data.pop("env_add_wait", None)
        ctx.user_data.pop("rename_wait", None)
        return await update.message.reply_text("✅ Cancelled.")

    if name == "ban" and uid == OWNER_ID and args:
        try:
            target = int(args[0])
            core.db.set_suspended(target, True)
            return await update.message.reply_text(f"🚫 User {target} banned.")
        except Exception:
            return await update.message.reply_text("Usage: /ban USER_ID")

    if name == "unban" and uid == OWNER_ID and args:
        try:
            target = int(args[0])
            core.db.set_suspended(target, False)
            return await update.message.reply_text(f"✅ User {target} unbanned.")
        except Exception:
            return await update.message.reply_text("Usage: /unban USER_ID")

    if name == "setplan" and uid == OWNER_ID and len(args) >= 2:
        try:
            target = int(args[0])
            plan = args[1].lower()
            if plan not in (PLAN_FREE, PLAN_PREMIUM):
                return await update.message.reply_text("Plan: free या premium")
            core.db.user(target)
            core.db.set_plan(target, plan)
            core.db.notify(target, "💎 Plan Changed", f"Your plan is now {plan.upper()}.")
            return await update.message.reply_text(f"✅ User {target} → {plan}")
        except Exception:
            return await update.message.reply_text("Usage: /setplan USER_ID free|premium")

    mapping = {
        "new": "upload",
        "projects": "projects",
        "health": "health",
        "guide": "guide",
        "stats": "stats",
        "dashboard": "stats",
        "hosting": "stats",
        "settings": "settings",
        "support": "support",
        "admin": "admin",
        "premium": "premium",
    }
    await show(mapping.get(name, name), uid, update.message, ctx.bot, ctx)


async def text_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    m = update.message
    t = m.text or ""
    uid = update.effective_user.id
    core.db.user(
        uid,
        update.effective_user.username or "",
        update.effective_user.first_name or "",
    )

    if ctx.user_data.pop("broadcast_wait", False):
        return await broadcast_message(m, ctx)

    # Env add flow: KEY=VALUE
    if ctx.user_data.get("env_add_wait"):
        ctx.user_data.pop("env_add_wait", None)
        if "=" not in t:
            return await m.reply_text("Format: <code>KEY=VALUE</code>", parse_mode="HTML")
        key, _, val = t.partition("=")
        key = key.strip().upper()
        val = val.strip()
        if not key or not val:
            return await m.reply_text("Invalid KEY=VALUE")
        core.db.set_env(uid, key, val, None)
        core.db.activity(uid, "env_add", key)
        return await m.reply_text(
            f"✅ Variable <b>{html.escape(key)}</b> saved (encrypted).",
            reply_markup=M([[btn("🔐 Env Menu", "envmenu")]]),
            parse_mode="HTML",
        )

    # Rename flow
    if ctx.user_data.get("rename_wait"):
        pid = ctx.user_data.pop("rename_wait")
        try:
            new_name = await asyncio.to_thread(core.rename, uid, pid, t.strip())
            return await m.reply_text(
                f"✅ Renamed to <b>{html.escape(str(new_name))}</b>",
                reply_markup=project_kb(pid),
                parse_mode="HTML",
            )
        except Exception as e:
            return await m.reply_text(f"❌ {e}")

    if "Mini App" in t or ui.small_caps("Mini App") in t:
        if not config.MINI_APP_URL:
            return await m.reply_text("Mini App के लिए HTTPS URL (MINI_APP_URL) चाहिए।")
        return await m.reply_text("🌈 Mini App खोलें 👇", reply_markup=M([[B(
            "🚀 Open Mini App", web_app=WebAppInfo(config.MINI_APP_URL), api_kwargs={"style": "success"})]]))

    mapping = {
        "Host Project": "upload",
        "My Projects": "projects",
        "Dashboard": "stats",
        "Premium": "premium",
        "Guide": "guide",
        "Menu": "home",
        "Variables": "envmenu",
        "Server Check": "health",
    }
    for key, act in mapping.items():
        if key in t or ui.small_caps(key) in t:
            return await show(act, uid, m, ctx.bot, ctx)
    if "Support" in t or ui.small_caps("Support") in t:
        return await show("support", uid, m, ctx.bot, ctx)


async def broadcast_message(message, ctx):
    if message.from_user.id != OWNER_ID:
        return
    users = core.db.users()
    sent = failed = 0
    status = await message.reply_text(f"📢 Broadcast शुरू · {len(users)} users")
    for u in users:
        if u.get("suspended"):
            continue
        try:
            await message.copy(chat_id=u["user_id"])
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)
    core.db.save_broadcast(len(users), sent, failed)
    await status.edit_text(
        f"✅ <b>Broadcast complete</b>\nTotal: {len(users)}\nSent: {sent}\nFailed: {failed}",
        parse_mode="HTML",
    )


async def document(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    m = update.message
    user = update.effective_user
    uid = user.id
    core.db.user(uid, user.username or "", user.first_name or "")

    if not core.allowed(uid) or (uid != OWNER_ID and not await gate(ctx.bot, uid)):
        return await m.reply_text("⛔ Upload की अनुमति नहीं है।")

    tmp = tempfile.mkdtemp()
    try:
        if (m.document.file_size or 0) > MAX_UPLOAD_MB * 1024 * 1024:
            return await m.reply_text(f"❌ File {MAX_UPLOAD_MB} MB se badi hai.")
        name = Path(m.document.file_name or "main.py").name
        path = Path(tmp) / name
        await (await m.document.get_file()).download_to_drive(path)
        pid = await asyncio.to_thread(core.add_project, uid, path, name)
        await m.reply_text(
            f"✅ <b>Project uploaded successfully!</b>\n\n"
            f"📦 Name: <b>{html.escape(name)}</b>\n"
            f"🆔 ID: <code>{pid}</code>\n\n"
            "अब ▶️ START दबाकर bot चला सकते हो।",
            reply_markup=project_kb(pid),
            parse_mode="HTML",
        )
    except Exception as e:
        await m.reply_text(f"❌ Upload failed:\n<code>{html.escape(str(e)[:600])}</code>", parse_mode="HTML")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


async def callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id
    data = q.data or ""
    action, _, pid = data.partition(":")

    if action == "broadcast":
        if uid != OWNER_ID:
            return await q.message.reply_text("Owner only.")
        ctx.user_data["broadcast_wait"] = True
        return await q.message.reply_text("Broadcast message भेजें।\nCancel: /cancel")

    if action == "envadd":
        ctx.user_data["env_add_wait"] = True
        return await q.message.reply_text(
            "➕ <b>ADD VARIABLE</b>\n\nFormat भेजें:\n<code>BOT_TOKEN=123:ABC</code>\n\nCancel: /cancel",
            parse_mode="HTML",
        )

    if action == "envview" and pid:
        # pid here is env id
        envs = core.db.list_env(uid, None)
        target = next((e for e in envs if str(e["id"]) == pid), None)
        if not target:
            return await q.message.reply_text("Variable नहीं मिला।")
        return await q.message.reply_text(
            f"🔑 <b>{html.escape(str(target['key']))}</b>\n"
            f"Value is encrypted and hidden for security.\n"
            f"Created: {target.get('created_at', '—')}",
            reply_markup=M(
                [
                    [btn("🗑 Delete", f"envdel:{pid}")],
                    [btn("🔙 Env Menu", "envmenu")],
                ]
            ),
            parse_mode="HTML",
        )

    if action == "envdel" and pid:
        core.db.delete_env(uid, int(pid))
        return await q.message.reply_text(
            "✅ Variable deleted.",
            reply_markup=M([[btn("🔐 Env Menu", "envmenu")]]),
        )

    if not core.allowed(uid) and action not in ("home", "guide", "support", "premium"):
        return

    # No project id → menu actions
    if not pid:
        return await show(action, uid, q.message, ctx.bot, ctx)

    # Project-scoped actions
    try:
        if action == "open":
            p = core.db.get_project(pid)
            if not p or p["user_id"] != uid:
                raise ValueError("Project नहीं मिला। यह पुराना button है या server का data reset हुआ है। My Projects खोलें या दोबारा upload करें।")
            # refresh status
            try:
                live = await asyncio.to_thread(
                    lambda: core.runner.status(uid, pid).get("status", p["status"])
                )
                p["status"] = live
                core.db.set_status(pid, live)
            except Exception:
                pass
            icon = ICON.get(p["status"], "⚪")
            return await q.message.reply_text(
                f"📦 <b>{html.escape(str(p['name']))}</b>\n\n"
                f"🆔 <code>{pid}</code>\n"
                f"🐍 Entry: <code>{html.escape(str(p['main_file']))}</code>\n"
                f"Status: {icon} <b>{p['status'].upper()}</b>\n"
                f"Created: {p.get('created_at', '—')}\n"
                f"Last start: {p.get('last_start') or '—'}\n"
                f"Last stop: {p.get('last_stop') or '—'}",
                reply_markup=project_kb(pid),
                parse_mode="HTML",
            )

        if action == "status":
            p = core.db.get_project(pid)
            if not p or p["user_id"] != uid:
                raise ValueError("Project नहीं मिला। यह पुराना button है या server का data reset हुआ है। My Projects खोलें या दोबारा upload करें।")
            try:
                live = await asyncio.to_thread(
                    lambda: core.runner.status(uid, pid).get("status", "unknown")
                )
            except Exception as e:
                live = f"error: {e}"
            return await q.message.reply_text(
                f"📊 <b>STATUS</b>\n\nProject: {html.escape(str(p['name']))}\nStatus: <b>{html.escape(str(live))}</b>",
                reply_markup=project_kb(pid),
                parse_mode="HTML",
            )

        if action == "psettings":
            return await q.message.reply_text(
                "⚙️ <b>PROJECT SETTINGS</b>",
                reply_markup=psettings_kb(pid),
                parse_mode="HTML",
            )

        if action == "rename":
            ctx.user_data["rename_wait"] = pid
            return await q.message.reply_text(
                "✏️ नया name भेजें (2–60 chars):\nCancel: /cancel"
            )

        if action == "penv":
            envs = core.db.list_env(uid, pid)
            rows = [[btn(f"🔑 {e['key']}", f"envview:{e['id']}")] for e in envs[:10]]
            rows.append([btn("➕ ADD (global)", "envadd")])
            rows.append([btn("🔙 Back", f"open:{pid}")])
            return await q.message.reply_text(
                f"🔐 Env vars for this project / global\nTotal: {len(envs)}",
                reply_markup=M(rows),
            )

        if action == "ask":
            return await q.edit_message_text(
                "⚠️ <b>पक्का delete करना है?</b>\nयह action undo नहीं हो सकता।",
                reply_markup=M(
                    [
                        [btn("✅ हाँ, Delete", f"delete:{pid}"), btn("❌ Cancel", "projects")]
                    ]
                ),
                parse_mode="HTML",
            )

        out = await asyncio.to_thread(core.control, uid, pid, action)
        if action == "logs":
            out = f"📋 <b>LIVE LOGS</b>\n\n<pre>{html.escape((out or 'No logs yet.')[-3000:])}</pre>"
            await q.message.reply_text(out, reply_markup=project_kb(pid), parse_mode="HTML")
        elif action == "delete":
            await q.message.reply_text("🗑 Project deleted successfully.", parse_mode="HTML")
        else:
            await q.message.reply_text(
                f"✅ Action complete\nStatus: <b>{html.escape(str(out))}</b>",
                reply_markup=project_kb(pid),
                parse_mode="HTML",
            )
    except Exception as e:
        await q.message.reply_text(f"❌ <code>{html.escape(str(e)[:600])}</code>", parse_mode="HTML")


async def logger(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    # only the owner's own files are backed up; other users' code and tokens stay private
    chat = core.db.setting("logger") or LOGGER_CHANNEL_ID
    m, u = update.effective_message, update.effective_user
    if chat and u and u.id == OWNER_ID and m.document and str(m.chat_id) != str(chat):
        try:
            await m.forward(chat_id=chat)
        except Exception as e:
            logging.warning("logger delivery failed: %s", e)


def build_application():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable missing.")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(
        CommandHandler(
            [
                "start", "new", "projects", "health", "guide", "stats",
                "dashboard", "hosting", "settings", "support", "admin",
                "premium", "broadcast", "cancel", "ban", "unban", "setplan",
            ],
            command,
        )
    )
    import features, extras, wizard
    wizard.register(app)
    features.register(app)
    extras.register(app)  # sirf owner commands (/users, /backup)
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.Document.ALL, document))
    app.add_handler(MessageHandler(filters.ALL, logger), group=1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_handler), group=0)
    return app


if __name__ == "__main__":
    import service
    asyncio.run(service.serve())
