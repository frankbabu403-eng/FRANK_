import asyncio, logging
import uvicorn
from config import WEB_HOST, PORT
from main import build_application
from webapp import app as web_app

logging.basicConfig(level=logging.INFO)

async def serve():
    bot=build_application()
    await bot.initialize()
    await bot.start()
    if bot.updater is None:
        raise RuntimeError("Telegram updater unavailable")
    await bot.updater.start_polling(allowed_updates=["message","callback_query"])
    config=uvicorn.Config(web_app,host=WEB_HOST,port=PORT,log_level="info")
    server=uvicorn.Server(config)
    try:
        await server.serve()
    finally:
        await bot.updater.stop()
        await bot.stop()
        await bot.shutdown()

if __name__=="__main__":
    asyncio.run(serve())
