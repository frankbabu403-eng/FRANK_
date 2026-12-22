import asyncio, logging, shutil, tempfile
from pathlib import Path
from telegram import (Update, InlineKeyboardButton as B, InlineKeyboardMarkup as M,
                      ReplyKeyboardMarkup, KeyboardButton as K, WebAppInfo)
from telegram.ext import (Application, CommandHandler, CallbackQueryHandler,
                          MessageHandler, filters)
from config import *
import core, extras

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # keeps bot token out of logs

BLUE, GREEN, RED = "primary", "success", "danger"
ICON = {"running": "🟢", "crashed": "🔴", "stopped": "⚪", "finished": "🔵"}

def btn(text, data=None, color=BLUE, **kw):
    return B(text, callback_data=data, style=color, **kw)

def home():
    rows = [[btn("🚀 Host करें", "upload", GREEN), btn("📂 My Projects", "projects")],
            [btn("✅ Hosting Check", "health", GREEN), btn("📖 Guide", "guide")],
            [btn("🆘 Support", url=SUPPORT_URL, color=RED),
             btn("👑 Owner", url=f"https://t.me/{OWNER_USERNAME}")]]
    if MINI_APP_URL:
        rows.insert(0, [btn("🌈 Mini App खोलें", web_app=WebAppInfo(MINI_APP_URL), color=GREEN)])
    return M(rows)

def bottom():
    return ReplyKeyboardMarkup([
        [K("🚀 Host करें", style=GREEN), K("📂 My Projects", style=BLUE)],
        [K("✅ Hosting Check", style=GREEN), K("📖 Guide", style=BLUE)],
        [K("🌈 Menu", style=BLUE), K("🆘 Support", style=RED)]], resize_keyboard=True)

def project_kb(pid):
    return M([[btn("▶️ Start", f"start:{pid}", GREEN), btn("⏹ Stop", f"stop:{pid}", RED)],
              [btn("🔄 Restart", f"restart:{pid}"), btn("📋 Logs", f"logs:{pid}")],
              [btn("🗑 Delete", f"ask:{pid}", RED), btn("🔙 Back", "projects")]])

GUIDE = ("📖 Guide\n\n1️⃣ .py या .zip file भेजें\n2️⃣ ▶️ Start दबाएँ\n3️⃣ 📋 Logs देखें\n\n"
         "ZIP में: main.py या bot.py, requirements.txt, और hosted bot का token .env में "
         "(BOT_TOKEN=...)")

async def gate(bot, uid):
    if not CHANNEL_ID:
        return True
    try:
        m = await bot.get_chat_member(CHANNEL_ID, uid)
        return m.status in ("member", "administrator", "creator")
    except Exception:
        return False

async def show(action, uid, msg, bot):
    core.db.user(uid)
    if not core.allowed(uid):
        return await msg.reply_text("⛔ अभी hosting सिर्फ Owner के लिए है।")
    if uid != OWNER_ID and not await gate(bot, uid):
        return await msg.reply_text("🔐 पहले channel join करें, फिर /start भेजें।",
                                    reply_markup=M([[btn("📢 Join", url=CHANNEL_URL or SUPPORT_URL)]]))
    if action == "projects":
        items = await asyncio.to_thread(core.projects, uid)
        rows = [[btn(f"{ICON.get(p['status'], '⚪')} {p['name']}", f"open:{p['project_id']}",
                     GREEN if p["status"] == "running" else BLUE)] for p in items]
        rows.append([btn("➕ नया Project", "upload", GREEN)])
        return await msg.reply_text("📂 आपके Projects" if items else "📂 कोई project नहीं है।", reply_markup=M(rows))
    if action == "health":
        try:
            text = await asyncio.to_thread(core.health)
            live = sum(p["status"] == "running" for p in await asyncio.to_thread(core.projects, uid))
            text += f"\n🟢 Live bots: {live}"
        except Exception as e:
            text = f"❌ Hosting काम नहीं कर रही: {e}"
        return await msg.reply_text(text)
    if action == "upload":
        return await msg.reply_text("📤 अपनी .py (single file) या .zip (पूरा project) file भेजें।")
    if action == "guide":
        return await msg.reply_text(GUIDE)
    await msg.reply_text("👑 FRANK HACKER PYTHON HOSTING ❤️", reply_markup=home())

async def command(update: Update, ctx):
    name = update.message.text.split()[0][1:].split("@")[0]
    uid = update.effective_user.id
    if name == "start":
        await update.message.reply_text("👋 Welcome! नीचे वाले buttons इस्तेमाल करें।", reply_markup=bottom())
    await show({"new": "upload"}.get(name, name), uid, update.message, ctx.bot)

async def text(update: Update, ctx):
    t = update.message.text
    if "Support" in t:
        return await update.message.reply_text("🆘 Support", reply_markup=M([[btn("Chat करें", url=SUPPORT_URL)]]))
    action = next((a for key, a in (("Host करें", "upload"), ("Projects", "projects"), ("Check", "health"),
                                    ("Guide", "guide"), ("Menu", "home")) if key in t), None)
    if action:
        await show(action, update.effective_user.id, update.message, ctx.bot)

async def document(update: Update, ctx):
    uid, doc = update.effective_user.id, update.message.document
    core.db.user(uid)
    if not core.allowed(uid) or (uid != OWNER_ID and not await gate(ctx.bot, uid)):
        return await update.message.reply_text("⛔ Upload की अनुमति नहीं है।")
    tmp = tempfile.mkdtemp()
    try:
        name = Path(doc.file_name or "main.py").name
        path = Path(tmp) / name
        await (await doc.get_file()).download_to_drive(path)
        pid = await asyncio.to_thread(core.add_project, uid, path, name)
        await update.message.reply_text(f"✅ Upload हो गया: {name}\nअब Start दबाएँ।", reply_markup=project_kb(pid))
    except Exception as e:
        await update.message.reply_text(f"❌ Upload failed: {str(e)[:500]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

async def callback(update: Update, ctx):
    q = update.callback_query
    await q.answer()
    uid, (action, _, pid) = q.from_user.id, q.data.partition(":")
    if not pid:
        return await show(action, uid, q.message, ctx.bot)
    if not core.allowed(uid):
        return
    try:
        if action == "open":
            p = next(p for p in await asyncio.to_thread(core.projects, uid) if p["project_id"] == pid)
            out = f"📦 {p['name']}\n🐍 {p['main_file']}\n{ICON.get(p['status'], '⚪')} {p['status']}"
        elif action == "ask":
            return await q.edit_message_text("पक्का delete करना है?", reply_markup=M(
                [[btn("हाँ, delete", f"delete:{pid}", RED), btn("नहीं", "projects")]]))
        else:
            out = await asyncio.to_thread(core.control, uid, pid, action)
            out = f"📋 Logs\n{out[-3500:]}" if action == "logs" else f"Status: {out}"
        await q.message.reply_text(out, reply_markup=None if action == "delete" else project_kb(pid))
    except Exception as e:
        await q.message.reply_text(f"❌ {str(e)[:500] or 'Project नहीं मिला'}")

def build_application():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable missing.")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler(["start", "new", "projects", "health", "guide"], command))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.Document.ALL, document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text))
    extras.register(app)
    return app

if __name__ == "__main__":
    import service  # starts bot + web server (Render needs an open port)
    asyncio.run(service.serve())
