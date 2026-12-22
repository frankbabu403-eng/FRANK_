import asyncio, httpx, uvicorn, backup
from telegram import BotCommand, MenuButtonWebApp, WebAppInfo
from config import PORT, URL_CANDIDATES, OWNER_ID
import core
async def watch(bot):
    last={p['project_id']:p['status'] for p in core.db.all_projects()}
    while True:
        try:
            for p in core.db.all_projects():
                try: st=(await asyncio.to_thread(core.runner.status,p['user_id'],p['project_id'])).get('status','unknown')
                except Exception: st='unknown'
                if st=='crashed' and last.get(p['project_id'])!='crashed':
                    await bot.send_message(p['user_id'],f"🔴 आपका project {p['name']} crash हो गया। Logs देखें।")
                    await bot.send_message(OWNER_ID,f"🔴 Project crash: {p['name']} · User {p['user_id']} · ID {p['project_id']}")
                last[p['project_id']]=st
                if st!='unknown': core.db.set_status(p['project_id'],st)
        except Exception as e: print('watch:',e)
        await asyncio.sleep(25)
async def menu(bot):
    await asyncio.sleep(5)
    for url in URL_CANDIDATES:
        try:
            async with httpx.AsyncClient(timeout=30) as h: r=await h.get(url+'/health')
            if r.json().get('ok') is True:
                return await bot.set_chat_menu_button(menu_button=MenuButtonWebApp('Frank Hosting',WebAppInfo(url)))
        except Exception as e: print('url check failed:',url,e)
    await bot.send_message(OWNER_ID,f'⚠️ Mini App URL काम नहीं कर रहा: {URL_CANDIDATES or "set नहीं है"}. MINI_APP_URL में इसी service का public URL डालें।')
async def background(bot):
    for step in (menu(bot),asyncio.to_thread(core.resume)):
        try: await step
        except Exception as e: print('startup:',e)
    await watch(bot)
async def backups(bot):
    while True:
        await asyncio.sleep(60)
        try: await backup.save(bot)
        except Exception as e: print('backup:',e)
async def serve():
    from main import build_application
    from webapp import app as web
    bot=build_application()
    async with bot:
        await backup.restore(bot.bot)
        await bot.start(); await bot.updater.start_polling(drop_pending_updates=False)
        try: await bot.bot.set_my_commands([BotCommand(c,d) for c,d in [('start','Main menu'),('new','Host a project'),('projects','My projects'),('health','Hosting check'),('guide','Guide')]])
        except Exception as e: print('commands:',e)
        tasks=[asyncio.create_task(background(bot.bot)),asyncio.create_task(backups(bot.bot))]
        try: await uvicorn.Server(uvicorn.Config(web,host='0.0.0.0',port=PORT,proxy_headers=True,forwarded_allow_ips='*')).serve()
        finally:
            for t in tasks: t.cancel()
            try: await backup.save(bot.bot)
            except Exception as e: print('backup:',e)
            await bot.updater.stop(); await bot.stop()
if __name__=='__main__': asyncio.run(serve())
