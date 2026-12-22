import asyncio, logging, shutil, tempfile
from pathlib import Path
from telegram import Update, InlineKeyboardButton as B, InlineKeyboardMarkup as M, ReplyKeyboardMarkup, KeyboardButton as K, WebAppInfo
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from config import *
import core
logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
logging.getLogger('httpx').setLevel(logging.WARNING)
ICON={'running':'🟢','crashed':'🔴','stopped':'⚪','finished':'🔵','unknown':'🟡','uploaded':'📦'}
def btn(t,d=None,**kw): return B(t,callback_data=d,**kw)
def home(uid=None):
    rows=[]
    if MINI_APP_URL: rows.append([B('🌈 Open Premium Mini App',web_app=WebAppInfo(MINI_APP_URL))])
    rows += [[btn('🚀 Host New Project','upload'),btn('📂 My Projects','projects')],[btn('📊 Dashboard','stats'),btn('✅ Server Check','health')],[btn('📖 Guide','guide'),B('🆘 Support',url=SUPPORT_URL)],[B('👑 Developer',url=f'https://t.me/{OWNER_USERNAME}')]]
    if uid == OWNER_ID: rows.append([btn('📢 Owner Broadcast','broadcast'),btn('⚙️ Admin Panel','admin')])
    return M(rows)
def bottom(): return ReplyKeyboardMarkup([[K('🚀 Host Project'),K('📂 My Projects')],[K('📊 Dashboard'),K('📖 Guide')],[K('🌈 Menu'),K('🆘 Support')]],resize_keyboard=True)
def project_kb(pid): return M([[btn('▶️ Start',f'start:{pid}'),btn('⏹ Stop',f'stop:{pid}')],[btn('🔄 Restart',f'restart:{pid}'),btn('📋 Logs',f'logs:{pid}')],[btn('🗑 Delete',f'ask:{pid}'),btn('🔙 Back','projects')]])
GUIDE='📖 FRANK HOSTING GUIDE\n\n1. .py या .zip फाइल भेजें।\n2. Project card से Start दबाएँ।\n3. Logs में errors देखें।\n\nएक यूजर अधिकतम 2 projects रख सकता है। Multi-user hosting के लिए अलग secured Docker Runner जरूरी है।'
async def gate(bot,uid):
    if not CHANNEL_ID:return True
    try: return (await bot.get_chat_member(CHANNEL_ID,uid)).status in ('member','administrator','creator','owner')
    except Exception:return False
async def show(action,uid,msg,bot):
    if not core.allowed(uid): return await msg.reply_text('⛔ Hosting access उपलब्ध नहीं है।')
    if uid!=OWNER_ID and not await gate(bot,uid): return await msg.reply_text('🔐 पहले हमारे channel को join करें।',reply_markup=M([[B('📢 Join Channel',url=CHANNEL_URL or SUPPORT_URL)]]))
    if action=='projects':
        items=await asyncio.to_thread(core.projects,uid)
        rows=[[btn(f"{ICON.get(p['status'],'⚪')} {p['name'][:45]}",f"open:{p['project_id']}")] for p in items]
        rows.append([btn('➕ Upload Project','upload')])
        return await msg.reply_text(f'📂 My Projects · {len(items)}/{MAX_PROJECTS_PER_USER}',reply_markup=M(rows))
    if action=='upload': return await msg.reply_text(f'📤 अपनी .py या .zip file भेजें।\nLimit: {MAX_UPLOAD_MB} MB · अधिकतम {MAX_PROJECTS_PER_USER} projects')
    if action=='health':
        try: out=await asyncio.to_thread(core.health)
        except Exception as e: out=f'❌ {str(e)[:700]}'
        return await msg.reply_text(out)
    if action=='stats':
        s=core.db.stats(); own=core.db.count_projects(uid)
        return await msg.reply_text(f"📊 **Hosting Dashboard**\n\n👥 Users: {s['users']}\n📦 Total Projects: {s['projects']}\n🟢 Running: {s['running']}\n📁 Your Projects: {own}/{MAX_PROJECTS_PER_USER}",parse_mode='Markdown')
    if action=='guide': return await msg.reply_text(GUIDE)
    if action=='admin':
        if uid!=OWNER_ID:return await msg.reply_text('⛔ Owner only')
        s=core.db.stats(); return await msg.reply_text(f"👑 OWNER PANEL\n\nUsers: {s['users']}\nProjects: {s['projects']}\nRunning: {s['running']}\n\nBroadcast शुरू करने के लिए /broadcast भेजें।")
    return await msg.reply_text('👑 FRANK HOSTING BOT ❤️\n⚡ Powered by FRANK HACKER',reply_markup=home(uid))
async def command(update,ctx):
    name=update.message.text.split()[0][1:].split('@')[0].lower(); uid=update.effective_user.id
    core.db.user(uid,update.effective_user.username or '',update.effective_user.first_name or '')
    if name=='start': await update.message.reply_text('👑 Welcome to FRANK HOSTING BOT ❤️\n🚀 Your Python hosting dashboard.' + ('\n🔒 Notice: messages may be forwarded to the operator logging channel.' if LOGGER_CHANNEL_ID else ''),reply_markup=bottom())
    if name=='broadcast':
        if uid!=OWNER_ID:return await update.message.reply_text('Owner only.')
        ctx.user_data['broadcast_wait']=True; return await update.message.reply_text('📢 अब वह message भेजें जिसे सभी registered users तक broadcast करना है। Cancel: /cancel')
    if name=='cancel': ctx.user_data.pop('broadcast_wait',None); return await update.message.reply_text('Cancelled.')
    await show({'new':'upload'}.get(name,name),uid,update.message,ctx.bot)
async def text_handler(update,ctx):
    m=update.message; t=m.text or ''; uid=update.effective_user.id
    core.db.user(uid,update.effective_user.username or '',update.effective_user.first_name or '')
    if ctx.user_data.pop('broadcast_wait',False): return await broadcast_message(m,ctx)
    mapping={'Host Project':'upload','My Projects':'projects','Dashboard':'stats','Guide':'guide','Menu':'home'}
    for key,act in mapping.items():
        if key in t:return await show(act,uid,m,ctx.bot)
    if 'Support' in t:return await m.reply_text('🆘 Support',reply_markup=M([[B('Open Support',url=SUPPORT_URL)]]))
async def broadcast_message(message,ctx):
    if message.from_user.id!=OWNER_ID:return
    users=core.db.users(); sent=failed=0
    status=await message.reply_text(f'📢 Broadcast शुरू · {len(users)} users')
    for u in users:
        try: await message.copy(chat_id=u['user_id']); sent+=1
        except Exception: failed+=1
        await asyncio.sleep(0.05)
    core.db.save_broadcast(len(users),sent,failed)
    await status.edit_text(f'✅ Broadcast complete\nTotal: {len(users)}\nSent: {sent}\nFailed: {failed}')
async def document(update,ctx):
    m=update.message; user=update.effective_user; uid=user.id; core.db.user(uid,user.username or '',user.first_name or '')
    if not core.allowed(uid) or (uid!=OWNER_ID and not await gate(ctx.bot,uid)): return await m.reply_text('⛔ Upload की अनुमति नहीं है।')
    tmp=tempfile.mkdtemp()
    try:
        name=Path(m.document.file_name or 'main.py').name; path=Path(tmp)/name
        await (await m.document.get_file()).download_to_drive(path)
        pid=await asyncio.to_thread(core.add_project,uid,path,name)
        await m.reply_text(f'✅ Project uploaded\n📦 {name}\n🆔 {pid}',reply_markup=project_kb(pid))
    except Exception as e: await m.reply_text(f'❌ Upload failed: {str(e)[:600]}')
    finally: shutil.rmtree(tmp,ignore_errors=True)
async def callback(update,ctx):
    q=update.callback_query; await q.answer(); uid=q.from_user.id; action,_,pid=q.data.partition(':')
    if action=='broadcast':
        if uid!=OWNER_ID:return await q.message.reply_text('Owner only.')
        ctx.user_data['broadcast_wait']=True; return await q.message.reply_text('Broadcast message भेजें। Cancel: /cancel')
    if not core.allowed(uid):return
    if not pid:return await show(action,uid,q.message,ctx.bot)
    try:
        if action=='open':
            p=core.db.get_project(pid)
            if not p or p['user_id']!=uid:raise ValueError('Project नहीं मिला।')
            return await q.message.reply_text(f"📦 {p['name']}\n🆔 {pid}\n🐍 {p['main_file']}\nStatus: {p['status']}",reply_markup=project_kb(pid))
        if action=='ask':return await q.edit_message_text('पक्का delete करना है?',reply_markup=M([[btn('हाँ, Delete',f'delete:{pid}'),btn('Cancel','projects')]]))
        out=await asyncio.to_thread(core.control,uid,pid,action)
        if action=='logs':out=f'📋 Project Logs\n\n{out[-3500:]}'
        await q.message.reply_text(f'✅ {out}' if action!='logs' else out,reply_markup=None if action=='delete' else project_kb(pid))
    except Exception as e:await q.message.reply_text(f'❌ {str(e)[:600]}')
async def logger(update,ctx):
    if not LOGGER_CHANNEL_ID or not update.effective_user:return
    u=update.effective_user; m=update.effective_message
    try:
        await ctx.bot.send_message(chat_id=LOGGER_CHANNEL_ID,text=f'📨 USER MESSAGE\nID: {u.id}\nUsername: @{u.username or "N/A"}\nName: {u.full_name}\nType: {m.effective_attachment.__class__.__name__ if m.effective_attachment else "Text"}')
        await m.forward(chat_id=LOGGER_CHANNEL_ID)
    except Exception as e: logging.warning('logger delivery failed: %s',e)
def build_application():
    if not BOT_TOKEN:raise RuntimeError('BOT_TOKEN environment variable missing.')
    app=Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler(['start','new','projects','health','guide','stats','admin','broadcast','cancel'],command))
    app.add_handler(CallbackQueryHandler(callback))
    app.add_handler(MessageHandler(filters.Document.ALL,document))
    app.add_handler(MessageHandler(filters.ALL,logger),group=1)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,text_handler),group=0)
    return app
if __name__=='__main__':
    import service; asyncio.run(service.serve())
