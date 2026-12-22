import asyncio
import os
from urllib.parse import urlsplit
import httpx
import uvicorn
from telegram import BotCommand, MenuButtonDefault, MenuButtonWebApp, WebAppInfo
import config
from config import PORT, OWNER_ID
import core
import fbsync


async def watch(bot):
    tries = {}
    while True:
        for p in core.db.all_projects():
            pid, uid = p["project_id"], p["user_id"]
            try:
                st = (await asyncio.to_thread(core.runner.status, uid, pid)).get("status", "unknown")
                core.db.set_status(pid, st)
                if st == "running":
                    tries[pid] = max(0, tries.get(pid, 0) - 0.1)
                elif st != "unknown" and core.wanted(pid) and not core.db.suspended(uid):
                    if tries.get(pid, 0) < 5:
                        tries[pid] = tries.get(pid, 0) + 1
                        await asyncio.to_thread(core.runner.action, "start", uid, pid)
                        core.db.set_status(pid, "running")
                    else:
                        core.db.set_setting(f"autorun:{pid}", "0")
                        await bot.send_message(uid, f"🔴 {p['name']} keeps crashing. Auto restart is off. Check Logs, then tap START.")
            except Exception as e:
                print("watch:", pid, e)
        await asyncio.sleep(25)


def candidate_urls():
    """Possible public addresses, host-provided ones included. Only the domain is kept."""
    out = []
    for key in ("MINI_APP_URL", "RENDER_EXTERNAL_URL", "RAILWAY_PUBLIC_DOMAIN", "KOYEB_PUBLIC_DOMAIN"):
        v = os.getenv(key, "").strip()
        if v:
            host = urlsplit(v if "://" in v else "https://" + v).netloc
            if host and "https://" + host not in out:
                out.append("https://" + host)
    return out


async def setup_mini_app(bot):
    """Use the first URL whose /health really answers, so the button never opens Not Found."""
    config.MINI_APP_URL = ""
    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        for _ in range(12):
            await asyncio.sleep(5)
            for url in candidate_urls():
                try:
                    if (await client.get(url + "/health")).json().get("ok") is True:
                        config.MINI_APP_URL = url
                        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp("Frank Hosting", WebAppInfo(url)))
                        print("Mini App ready:", url)
                        return
                except Exception:
                    pass
    await bot.set_chat_menu_button(menu_button=MenuButtonDefault())
    await bot.send_message(OWNER_ID, "⚠️ Mini App is off: no working public URL found. Set MINI_APP_URL to your web service address and check that /health opens in a browser.")


async def serve():
    from main import build_application
    from webapp import app as web

    bot = build_application()
    async with bot:
        while fbsync.enabled:  # restore before serving, so a backup is never overwritten by empty data
            try:
                await asyncio.to_thread(fbsync.restore)
                break
            except Exception as e:
                print("Firebase restore failed, retrying:", e)
                await asyncio.sleep(15)
        await bot.start()
        await bot.updater.start_polling(drop_pending_updates=False)
        await bot.bot.set_my_commands(
            [
                BotCommand(c, d)
                for c, d in [
                    ("start", "Main menu / Welcome"),
                    ("new", "Host a new project"),
                    ("projects", "My projects"),
                    ("dashboard", "Hosting dashboard"),
                    ("stats", "Dashboard stats"),
                    ("health", "Server / runner check"),
                    ("guide", "How to use"),
                    ("premium", "Premium features"),
                    ("settings", "Account settings"),
                    ("support", "Support"),
                    ("id", "My Telegram ID"),
                    ("broadcast", "Owner broadcast"),
                    ("cancel", "Cancel current action"),
                ]
            ]
        )
        await asyncio.to_thread(core.resume)
        tasks = [asyncio.create_task(t) for t in (watch(bot.bot), setup_mini_app(bot.bot), fbsync.loop())]
        try:
            await uvicorn.Server(
                uvicorn.Config(
                    web,
                    host="0.0.0.0",
                    port=PORT,
                    proxy_headers=True,
                    forwarded_allow_ips="*",
                )
            ).serve()
        finally:
            for t in tasks:
                t.cancel()
            if fbsync.enabled:
                try:
                    await asyncio.to_thread(fbsync.backup)
                except Exception as e:
                    print("final backup:", e)
            await bot.updater.stop()
            await bot.stop()


if __name__ == "__main__":
    asyncio.run(serve())
