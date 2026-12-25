"""Hosting wizard: Bot token → File → सिर्फ ज़रूरी variables → Auto start."""
import asyncio, html, shutil, tempfile
from pathlib import Path
import httpx
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
from telegram.ext import (ApplicationHandlerStop, CallbackQueryHandler, CommandHandler,
                          MessageHandler, filters)
from config import BOT_TOKEN, MAX_UPLOAD_MB, OWNER_ID
import core, features, ui

MENU = ("Host Project", "My Projects", "Dashboard", "Premium", "Guide", "Menu",
        "Support", "Variables", "Server Check", "Mini App")


def kb(skip=True):
    row = [B("⏭ Skip", callback_data="wz:skip", api_kwargs={"style": "primary"})] if skip else []
    return M([row + [B("❌ Cancel", callback_data="wz:cancel", api_kwargs={"style": "danger"})]])


async def may_host(bot, uid):
    from main import gate
    return core.allowed(uid) and (uid == OWNER_ID or await gate(bot, uid))


async def begin(update, ctx):
    u, m = update.effective_user, update.effective_message
    core.db.user(u.id, u.username or "", u.first_name or "")
    if m.chat.type != "private" or not await may_host(ctx.bot, u.id):
        await m.reply_text("⛔ Hosting सिर्फ allowed users के private chat में होती है।")
        return
    for k in ("env_add_wait", "rename_wait", "broadcast_wait"):
        ctx.user_data.pop(k, None)
    ctx.user_data["wz"] = {"step": "token"}
    await m.reply_text("🤖 <b>Step 1/3: Bot Token</b>\n\n@BotFather वाला token भेजें।\n"
                       "Bot नहीं है (सादा Python app) तो Skip दबाएँ।", parse_mode="HTML", reply_markup=kb())


async def start_cmd(update, ctx):
    await begin(update, ctx)
    raise ApplicationHandlerStop


async def ask_file(msg, w):
    w["step"] = "file"
    await msg.reply_text("📦 <b>Step 2/3: File</b>\n\nअब .zip या .py file भेजें।", parse_mode="HTML", reply_markup=kb(False))


async def next_env(msg, ctx, uid, w):
    if w["need"]:
        w["step"] = "env"
        key = w["need"][0]
        return await msg.reply_text(f"🔐 <b>Step 3/3</b> · बाकी {len(w['need'])}\n\n<code>{key}</code> की value भेजें।",
                                    parse_mode="HTML", reply_markup=kb())
    ctx.user_data.pop("wz", None)
    ctx.application.create_task(features.deploy(msg, uid, w["pid"], "start"))


async def text(update, ctx):
    m, uid = update.effective_message, update.effective_user.id
    t = (m.text or "").strip()
    if any(k in t or ui.small_caps(k) in t for k in MENU) and len(t) < 25:
        ctx.user_data.pop("wz", None)
        if "Host Project" in t or ui.small_caps("Host Project") in t:
            await begin(update, ctx)
            raise ApplicationHandlerStop
        return
    w = ctx.user_data.get("wz")
    if not w:
        return
    if w["step"] == "token":
        if not core.TOKEN_RE.fullmatch(t) or t == BOT_TOKEN:
            await m.reply_text("❌ अपने bot का सही token भेजें (123456:ABC...)।", reply_markup=kb())
        else:
            try:
                async with httpx.AsyncClient(timeout=10) as c:
                    bad = (await c.get(f"https://api.telegram.org/bot{t}/getMe")).status_code in (401, 404)
            except httpx.HTTPError:
                bad = False
            try:
                await m.delete()
            except Exception:
                pass
            if bad:
                await ctx.bot.send_message(m.chat_id, "❌ Token काम नहीं कर रहा। नया token भेजें।", reply_markup=kb())
            else:
                w["token"] = t
                w["step"] = "file"
                await ctx.bot.send_message(m.chat_id, "✅ Token सही है।\n\n📦 अब .zip या .py file भेजें।", reply_markup=kb(False))
    elif w["step"] == "env":
        lines = [x.partition("=") for x in t.splitlines()]
        pairs = [(k.strip().upper(), v.strip()) for k, eq, v in lines if eq and k.strip().upper() in w["need"] and v.strip()]
        for k, v in dict(pairs or [(w["need"][0], t)]).items():
            core.db.set_env(uid, k, v, w["pid"])
            w["need"].remove(k)
        try:
            await m.delete()
        except Exception:
            pass
        await next_env(m, ctx, uid, w)
    else:
        await ask_file(m, w)
    raise ApplicationHandlerStop


async def document(update, ctx):
    m, uid = update.effective_message, update.effective_user.id
    if ctx.user_data.get("broadcast_wait") or m.chat.type != "private":
        return
    from main import logger, project_kb
    u = update.effective_user
    core.db.user(uid, u.username or "", u.first_name or "")
    if not await may_host(ctx.bot, uid):
        await m.reply_text("⛔ Upload की अनुमति नहीं है।")
        raise ApplicationHandlerStop
    await logger(update, ctx)
    w = ctx.user_data.get("wz") or {}
    tmp = tempfile.mkdtemp()
    try:
        if (m.document.file_size or 0) > min(MAX_UPLOAD_MB, 20) * 1024 * 1024:
            raise ValueError("Telegram bot 20 MB से बड़ी file नहीं ले सकता।")
        name = Path(m.document.file_name or "main.py").name
        path = Path(tmp) / name
        await (await m.document.get_file()).download_to_drive(path)
        pid = await asyncio.to_thread(core.add_project, uid, path, name, w.get("token", ""))
        w.update(pid=pid, need=features.missing_keys(uid, pid))
        ctx.user_data["wz"] = w
        await m.reply_text(f"✅ <b>Upload हो गया</b>\n📦 {html.escape(name)}\n🆔 <code>{pid}</code>",
                           parse_mode="HTML", reply_markup=project_kb(pid))
        await next_env(m, ctx, uid, w)
    except Exception as e:
        await m.reply_text(f"❌ Upload failed:\n<pre>{html.escape(str(e)[:900])}</pre>", parse_mode="HTML")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    raise ApplicationHandlerStop


async def buttons(update, ctx):
    q = update.callback_query
    await q.answer()
    w = ctx.user_data.get("wz")
    if q.data == "upload":
        # callback message bot का होता है, user q.from_user है
        await begin(update, ctx)
    elif q.data == "wz:cancel":
        ctx.user_data.pop("wz", None)
        await q.message.reply_text("✅ Cancel हो गया।")
    elif w and w["step"] == "token":
        await ask_file(q.message, w)
    elif w and w["step"] == "env":
        w["need"].pop(0)
        await next_env(q.message, ctx, q.from_user.id, w)
    raise ApplicationHandlerStop


async def cancel(update, ctx):
    if ctx.user_data.pop("wz", None):
        await update.effective_message.reply_text("✅ Cancel हो गया।")
        raise ApplicationHandlerStop


def register(app):
    g = -2
    app.add_handler(CallbackQueryHandler(buttons, pattern=r"^(upload$|wz:)"), group=g)
    app.add_handler(CommandHandler("new", start_cmd), group=g)
    app.add_handler(CommandHandler("cancel", cancel), group=g)
    app.add_handler(MessageHandler(filters.Document.ALL, document), group=g)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text), group=g)
