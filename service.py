import asyncio
import uvicorn
from telegram import BotCommand, MenuButtonWebApp, WebAppInfo
from config import PORT, MINI_APP_URL, OWNER_ID
import core

async def watch(bot):
    """DM the owner when a running project crashes."""
    last = {}
    while True:
        try:
            for p in await asyncio.to_thread(core.projects, OWNER_ID):
                pid, st = p["project_id"], p["status"]
                if st == "crashed" and last.get(pid) == "running":
                    await bot.send_message(OWNER_ID, f"🔴 {p['name']} crash हो गया। Logs देखें।")
                last[pid] = st
        except Exception as e:
            print("watch:", e)
        await asyncio.sleep(20)

async def serve():
    from main import build_application
    from webapp import app as web
    bot = build_application()
    async with bot:
        await bot.start()
        await bot.updater.start_polling()
        await bot.bot.set_my_commands([BotCommand(c, d) for c, d in (
            ("start", "Menu"), ("new", "नया project"), ("projects", "My projects"),
            ("health", "Hosting check"), ("guide", "Guide"))])
        if MINI_APP_URL:
            await bot.bot.set_chat_menu_button(menu_button=MenuButtonWebApp("Mini App", WebAppInfo(MINI_APP_URL)))
        core.resume()
        task = asyncio.create_task(watch(bot.bot))
        try:
            await uvicorn.Server(uvicorn.Config(web, host="0.0.0.0", port=PORT)).serve()
        finally:
            task.cancel()
            await bot.updater.stop()
            await bot.stop()

if __name__ == "__main__":
    asyncio.run(serve())
