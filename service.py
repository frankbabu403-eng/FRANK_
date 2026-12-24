import asyncio
import uvicorn
from telegram import BotCommand, MenuButtonWebApp, WebAppInfo
import config
from config import PORT, OWNER_ID
import os, re, shutil, subprocess, threading
import core
import html as _html


async def watch(bot):
    last = {p["project_id"]: p["status"] for p in core.db.all_projects()}
    while True:
        try:
            for p in core.db.all_projects():
                try:
                    st = (
                        await asyncio.to_thread(
                            core.runner.status, p["user_id"], p["project_id"]
                        )
                    ).get("status", "unknown")
                except Exception:
                    st = "unknown"
                if st == "crashed" and last.get(p["project_id"]) in ("running", "deploying"):
                    core.log(f"🔴 Crash: {p['name']} [{p['project_id']}]")
                    try:
                        await bot.send_message(
                            p["user_id"],
                            f"🔴 आपका project <b>{_html.escape(str(p['name']))}</b> crash हो गया।\nLogs देखें।",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass
                    try:
                        await bot.send_message(
                            OWNER_ID,
                            f"🔴 Project crash: {p['name']} · User {p['user_id']} · ID {p['project_id']}",
                        )
                    except Exception:
                        pass
                    core.db.notify(
                        p["user_id"],
                        "🔴 Application Crashed",
                        f"Project {p['name']} crashed. Check logs.",
                    )
                last[p["project_id"]] = st
                if st != "unknown":
                    core.db.set_status(p["project_id"], st)
        except Exception as e:
            print("watch:", e)
        await asyncio.sleep(25)


def tunnel():
    """No domain on a VPS? Get a free HTTPS URL from a Cloudflare quick tunnel."""
    exe = shutil.which("cloudflared")
    if config.MINI_APP_URL or not exe or os.getenv("TUNNEL", "1") != "1":
        return
    ready, proc = threading.Event(), subprocess.Popen(
        [exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    def drain():
        for line in proc.stderr:
            m = re.search(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com", line)
            if m and not ready.is_set():
                config.MINI_APP_URL = m.group(0)
                ready.set()
    threading.Thread(target=drain, daemon=True).start()
    ready.wait(40)


async def serve():
    from main import build_application
    from webapp import app as web

    await asyncio.to_thread(tunnel)
    print("Mini App:", config.MINI_APP_URL or "OFF (HTTPS URL नहीं है)")
    bot = build_application()
    async with bot:
        await bot.start()
        await bot.updater.start_polling(drop_pending_updates=False)
        await bot.bot.set_my_commands(
            [
                BotCommand(c, d)
                for c, d in [
                    ("start", "Main menu / Welcome"),
                    ("new", "Host a new project"),
                    ("repo", "Host from GitHub"),
                    ("env", "Set project variables"),
                    ("app", "Mini App link"),
                    ("setlogger", "Owner: set log group"),
                    ("removelogger", "Owner: remove log group"),
                    ("setwelcome", "Owner: welcome video"),
                    ("projects", "My projects"),
                    ("dashboard", "Hosting dashboard"),
                    ("stats", "Dashboard stats"),
                    ("health", "Server / runner check"),
                    ("guide", "How to use"),
                    ("premium", "Premium features"),
                    ("settings", "Account settings"),
                    ("support", "Support"),
                    ("broadcast", "Owner broadcast"),
                    ("cancel", "Cancel current action"),
                ]
            ]
        )
        if config.MINI_APP_URL:
            try:
                await bot.bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp("Frank Hosting", WebAppInfo(config.MINI_APP_URL))
                )
            except Exception as e:
                print("menu button:", e)
        await asyncio.to_thread(core.resume)
        task = asyncio.create_task(watch(bot.bot))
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
            task.cancel()
            await bot.updater.stop()
            await bot.stop()


if __name__ == "__main__":
    asyncio.run(serve())
