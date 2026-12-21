import asyncio, logging, os, tempfile, zipfile, shutil
from pathlib import Path, PurePosixPath
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters
from config import *
from database import Database
from runner_client import RunnerClient, RunnerError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log=logging.getLogger("frank-hosting")
db=Database(); db.init(); runner=RunnerClient()
pending=set()

def home():
    rows=[[InlineKeyboardButton("🚀 Start Hosting",callback_data="upload"),
           InlineKeyboardButton("📂 My Projects",callback_data="projects")],
          [InlineKeyboardButton("📊 Dashboard",callback_data="dashboard"),
           InlineKeyboardButton("📖 Hosting Guide",callback_data="guide")],
          [InlineKeyboardButton("🆘 Support",url=SUPPORT_URL),
           InlineKeyboardButton("👑 Owner",url=f"https://t.me/{OWNER_USERNAME}")]]
    if MINI_APP_URL:
        rows.insert(2,[InlineKeyboardButton("🌈 Open Mini App",web_app=WebAppInfo(url=MINI_APP_URL))])
    return InlineKeyboardMarkup(rows)

def project_kb(pid,status):
    return InlineKeyboardMarkup([
      [InlineKeyboardButton("▶️ Start",callback_data=f"start:{pid}"),InlineKeyboardButton("⏹ Stop",callback_data=f"stop:{pid}")],
      [InlineKeyboardButton("🔄 Restart",callback_data=f"restart:{pid}"),InlineKeyboardButton("📋 Logs",callback_data=f"logs:{pid}")],
      [InlineKeyboardButton("🗑 Delete",callback_data=f"delete:{pid}")],
      [InlineKeyboardButton("🔙 Projects",callback_data="projects")]])

async def gate(update):
    if not CHANNEL_ID: return True
    try:
        m=await update.get_bot().get_chat_member(CHANNEL_ID,update.effective_user.id)
        return m.status in ("member","administrator","creator")
    except Exception:
        return False

async def start(update:Update,ctx:ContextTypes.DEFAULT_TYPE):
    u=update.effective_user; db.user(u.id,u.username or "",u.first_name or "")
    if db.suspended(u.id):
        await update.message.reply_text("⛔ Account suspended. Support se contact karein."); return
    if not await gate(update):
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("📢 Join Channel",url=CHANNEL_URL or "https://t.me/")],
                                 [InlineKeyboardButton("✅ Verify",callback_data="verify")]])
        await update.message.reply_text("🔐 Hosting use karne ke liye pehle required channel join karein.",reply_markup=kb); return
    await update.message.reply_text(
      "👑 WELCOME TO FRANK HACKER PYTHON HOSTING ❤️\n\n"
      "🚀 Your Personal Python Hosting Platform\n"
      "📄 Single .py and 📦 ZIP projects\n"
      "📊 Project dashboard & logs\n"
      "🔔 Crash status and notifications\n\n"
      "Upload your Python project to get started.",reply_markup=home())

async def new(update,ctx):
    uid=update.effective_user.id; db.user(uid,update.effective_user.username or "",update.effective_user.first_name or "")
    if db.suspended(uid): return await update.message.reply_text("⛔ Account suspended.")
    pending.add(uid)
    kb=InlineKeyboardMarkup([[InlineKeyboardButton("📄 Single .py",callback_data="choose_py"),
                              InlineKeyboardButton("📦 ZIP Project",callback_data="choose_zip")],
                             [InlineKeyboardButton("🔙 Back",callback_data="home")]])
    await update.message.reply_text("Upload format choose karein:",reply_markup=kb)

async def projects_message(target,uid):
    ps=db.list_projects(uid)
    if not ps: return await target.reply_text("📂 Abhi koi project nahi hai.",reply_markup=home())
    rows=[]
    for p in ps:
        rows.append([InlineKeyboardButton(f"📦 {p['name']} · {p['status']}",callback_data=f"project:{p['project_id']}")])
    rows.append([InlineKeyboardButton("🔙 Home",callback_data="home")])
    await target.reply_text("📂 YOUR PROJECTS",reply_markup=InlineKeyboardMarkup(rows))

def safe_zip_extract(zpath,dest):
    root=dest.resolve(); total=0
    with zipfile.ZipFile(zpath) as z:
        for i in z.infolist():
            n=i.filename.replace("\\","/")
            pp=PurePosixPath(n)
            if pp.is_absolute() or ".." in pp.parts: raise ValueError("ZIP contains unsafe path.")
            total+=i.file_size
            if i.file_size>25*1024*1024 or total>MAX_ZIP_UNPACK_MB*1024*1024: raise ValueError("ZIP extraction limit exceeded.")
        z.extractall(dest)

def find_main(d):
    candidates=["main.py","bot.py","app.py","run.py"]
    for name in candidates:
        hits=list(d.rglob(name))
        if hits: return hits[0].relative_to(d).as_posix()
    py=list(d.rglob("*.py"))
    return py[0].relative_to(d).as_posix() if py else None

async def document(update:Update,ctx):
    uid=update.effective_user.id
    if uid not in pending: return
    doc=update.message.document
    if not doc: return
    name=Path(doc.file_name or "project").name
    ext=Path(name).suffix.lower()
    if ext not in (".py",".zip"):
        return await update.message.reply_text("Sirf .py ya .zip file bhejein.")
    if doc.file_size and doc.file_size>MAX_UPLOAD_MB*1024*1024:
        return await update.message.reply_text(f"Telegram upload limit/configured limit {MAX_UPLOAD_MB} MB hai.")
    if db.count_projects(uid)>=MAX_PROJECTS_PER_USER and uid!=OWNER_ID:
        return await update.message.reply_text(f"Project limit reached ({MAX_PROJECTS_PER_USER}).")
    temp=tempfile.mkdtemp(prefix="fh-upload-")
    try:
        f=await doc.get_file(); src=Path(temp)/name
        await f.download_to_drive(custom_path=str(src))
        content=Path(temp)/"content"; content.mkdir()
        if ext==".zip": safe_zip_extract(src,content)
        else: shutil.copy2(src,content/"main.py")
        mainfile=find_main(content)
        if not mainfile: raise ValueError("ZIP ke andar koi Python startup file nahi mili.")
        pid=db.create_project(uid,Path(name).stem[:60],mainfile)
        archive=Path(temp)/"project.zip"
        with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
            for x in content.rglob("*"):
                if x.is_file(): z.write(x,x.relative_to(content))
        runner.upload(uid,pid,str(archive),name,mainfile)
        db.event(pid,uid,"uploaded",f"{name} / {mainfile}")
        db.set_status(pid,"uploaded"); pending.discard(uid)
        await update.message.reply_text(f"✅ Project uploaded!\n📦 {name}\n🆔 `{pid}`\n🐍 Startup: `{mainfile}`",parse_mode="Markdown",reply_markup=project_kb(pid,"uploaded"))
    except Exception as e:
        log.exception("upload failed")
        await update.message.reply_text(f"❌ Upload failed: {str(e)[:700]}")
    finally: shutil.rmtree(temp,ignore_errors=True)

async def callback(update:Update,ctx):
    q=update.callback_query; await q.answer()
    uid=q.from_user.id; data=q.data or ""
    if data=="home": return await q.edit_message_text("👑 FRANK HACKER PYTHON HOSTING ❤️",reply_markup=home())
    if data=="upload": return await new_from_callback(q,uid)
    if data in ("choose_py","choose_zip"):
        pending.add(uid); return await q.edit_message_text("Ab selected format ki file Telegram document ke roop mein bhejein.")
    if data=="verify":
        ok=await gate(update)
        return await q.edit_message_text("✅ Verification successful." if ok else "❌ Channel join detect nahi hua.",reply_markup=home() if ok else None)
    if data=="projects": return await projects_message(q.message,uid)
    if data=="dashboard":
        s=db.stats(uid); return await q.edit_message_text(f"📊 DASHBOARD\n🆔 User: {uid}\n📦 Total projects: {s['projects']}",reply_markup=home())
    if data=="guide": return await q.edit_message_text("📖 Send /new, choose .py or .zip, upload your file. Runner connection is required to execute projects.",reply_markup=home())
    if ":" not in data: return
    action,pid=data.split(":",1); p=db.get_project(pid)
    if not p or (p["user_id"]!=uid and uid!=OWNER_ID):
        return await q.edit_message_text("❌ Project not found / access denied.",reply_markup=home())
    try:
        if action=="project":
            st=runner.status(p["user_id"],pid).get("status","unknown")
            db.set_status(pid,st)
            return await q.edit_message_text(f"📦 {p['name']}\n🆔 {pid}\n🐍 {p['main_file']}\nStatus: {st}",reply_markup=project_kb(pid,st))
        if action in ("start","stop","restart"):
            result=runner.action(action,p["user_id"],pid); st=result.get("status",action+"ed")
            db.set_status(pid,st); db.event(pid,p["user_id"],action,str(result))
            return await q.edit_message_text(f"✅ {action.title()} request complete.\nStatus: {st}",reply_markup=project_kb(pid,st))
        if action=="logs":
            out=runner.logs(p["user_id"],pid).get("logs","No logs")
            return await q.edit_message_text("📋 LAST LOGS\n"+out[-3500:],reply_markup=project_kb(pid,p["status"]))
        if action=="delete":
            runner.delete(p["user_id"],pid); db.delete_project(pid)
            return await q.edit_message_text("🗑 Project deleted.",reply_markup=home())
    except RunnerError as e:
        return await q.edit_message_text("⚠️ "+str(e)[:900],reply_markup=home())
    except Exception as e:
        log.exception("callback error"); return await q.edit_message_text("❌ Action failed: "+str(e)[:500],reply_markup=home())

async def new_from_callback(q,uid):
    pending.add(uid)
    await q.edit_message_text("📤 /new ya neeche format select karke .py / .zip file bhejein.")

async def admin(update,ctx):
    if update.effective_user.id!=OWNER_ID: return await update.message.reply_text("Access denied.")
    s=db.stats()
    await update.message.reply_text(f"👑 ADMIN PANEL\nUsers: {s['users']}\nProjects: {s['projects']}")

async def error_handler(update,ctx):
    log.exception("Unhandled Telegram handler exception",exc_info=ctx.error)

def build_application():
    if not BOT_TOKEN: raise RuntimeError("BOT_TOKEN environment variable missing.")
    application=Application.builder().token(BOT_TOKEN).build()
    application.add_handler(CommandHandler("start",start))
    application.add_handler(CommandHandler("new",new))
    application.add_handler(CommandHandler("projects",projects_command))
    application.add_handler(CommandHandler("admin",admin))
    application.add_handler(CallbackQueryHandler(callback))
    application.add_handler(MessageHandler(filters.Document.ALL,document))
    application.add_error_handler(error_handler)
    return application

async def projects_command(update:Update, context:ContextTypes.DEFAULT_TYPE):
    await projects_message(update.message, update.effective_user.id)

def main():
    build_application().run_polling(allowed_updates=Update.ALL_TYPES)

if __name__=="__main__": main()
