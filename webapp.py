import os, json, hmac, hashlib, time
from urllib.parse import parse_qsl
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from config import BOT_TOKEN
from database import Database

app=FastAPI(title="Frank Hosting Mini App")
db=Database(); db.init()

def verify_init_data(raw):
    if not BOT_TOKEN or not raw: return None
    data=dict(parse_qsl(raw,keep_blank_values=True))
    received=data.pop("hash",None)
    if not received: return None
    check="\n".join(f"{k}={v}" for k,v in sorted(data.items()))
    secret=hmac.new(b"WebAppData",BOT_TOKEN.encode(),hashlib.sha256).digest()
    calculated=hmac.new(secret,check.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated,received): return None
    if int(time.time())-int(data.get("auth_date","0"))>86400: return None
    try: return json.loads(data["user"])
    except Exception: return None

@app.get("/",response_class=HTMLResponse)
def index():
    return HTMLResponse("""<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
    <script src="https://telegram.org/js/telegram-web-app.js"></script><title>Frank Hosting</title>
    <style>
    *{box-sizing:border-box}body{margin:0;padding:22px;font-family:system-ui;background:linear-gradient(135deg,#090d1c,#17113b,#092b3b);color:#fff}
    .card{background:#ffffff12;border:1px solid #ffffff25;border-radius:18px;padding:18px;margin:12px 0;backdrop-filter:blur(12px)}
    h1{font-size:24px;margin:4px 0;color:#ffd66b}.muted{color:#b9c4dc}.pill{display:inline-block;padding:5px 10px;border-radius:20px;background:#1b9d6b}
    button{border:0;border-radius:10px;padding:10px 14px;margin:5px;background:#6d5dfc;color:white;font-weight:700}
    </style></head><body><h1>👑 FRANK HACKER HOSTING</h1><p class=muted>Premium Project Dashboard</p>
    <div class=card><b>Account</b><p id=user>Telegram authentication required</p><div id=stats></div></div>
    <div class=card><b>My Projects</b><div id=projects class=muted>Open this Mini App from your Telegram bot.</div></div>
    <script>
    const tg=window.Telegram?.WebApp; if(tg){tg.ready();tg.expand();}
    async function load(){if(!tg?.initData){return}const r=await fetch('/api/projects',{headers:{'X-Telegram-Init-Data':tg.initData}});if(!r.ok){document.getElementById('projects').textContent='Authentication failed';return}
    const d=await r.json();document.getElementById('user').textContent='Telegram ID: '+d.user_id;
    document.getElementById('stats').textContent='Total projects: '+d.projects.length;
    document.getElementById('projects').innerHTML=d.projects.map(p=>`<div class=card><b>${p.name}</b><p class=muted>${p.project_id} · ${p.status}</p></div>`).join('')||'No projects yet';}
    load();
    </script></body></html>""")

@app.get("/api/projects")
async def api_projects(request:Request):
    user=verify_init_data(request.headers.get("X-Telegram-Init-Data",""))
    if not user: raise HTTPException(401,"Invalid Telegram WebApp authentication")
    uid=int(user["id"])
    return {"user_id":uid,"projects":db.list_projects(uid)}
