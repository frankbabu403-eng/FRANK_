import os, json, hmac, hashlib, time
from urllib.parse import parse_qsl
from fastapi import FastAPI, Request, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse
from pathlib import Path
import tempfile
from config import BOT_TOKEN, MAX_UPLOAD_MB
import core

app=FastAPI(title="Frank Hosting Mini App")

def verify_init_data(raw):
    if not BOT_TOKEN or not raw: return None
    data=dict(parse_qsl(raw,keep_blank_values=True))
    received=data.pop("hash",None)
    if not received: return None
    check="\n".join(f"{k}={v}" for k,v in sorted(data.items()))
    secret=hmac.new(b"WebAppData",BOT_TOKEN.encode(),hashlib.sha256).digest()
    calculated=hmac.new(secret,check.encode(),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated,received): return None
    try: age = int(time.time()) - int(data.get('auth_date','0'))
    except (TypeError, ValueError): return None
    if age > 86400 or age < -60: return None
    try: return json.loads(data["user"])
    except Exception: return None

@app.get("/",response_class=HTMLResponse)
def index():
    return (Path(__file__).parent/"index.html").read_text(encoding="utf-8")

@app.get("/health")
def health():
    return {"ok":True}

def user_id(request):
    user=verify_init_data(request.headers.get("X-Telegram-Init-Data",""))
    if not user: raise HTTPException(401,"Open the Mini App from inside the bot")
    uid=int(user["id"]); core.db.user(uid, user.get('username',''), user.get('first_name',''))
    if not core.allowed(uid): raise HTTPException(403,"Hosting access is not available")
    return uid

@app.get("/api/projects")
def api_projects(request:Request):
    return {"projects":core.projects(user_id(request))}

@app.get("/api/check")
def api_check(request:Request):
    user_id(request)
    try: return {"message":core.health()}
    except Exception as e: raise HTTPException(500,str(e))

@app.post("/api/upload")
def api_upload(request:Request,file:UploadFile=File(...)):
    uid=user_id(request); name=Path(file.filename or "main.py").name
    with tempfile.TemporaryDirectory() as t:
        path=Path(t)/name
        path.write_bytes(file.file.read(MAX_UPLOAD_MB*1024*1024+1))
        try: return {"id":core.add_project(uid,path,name)}
        except Exception as e: raise HTTPException(400,str(e))

@app.post("/api/projects/{pid}/{action}")
def api_control(pid:str,action:str,request:Request):
    uid=user_id(request)
    try: return {"result":core.control(uid,pid,action)}
    except Exception as e: raise HTTPException(400,str(e))

@app.get("/{path:path}", response_class=HTMLResponse)
def fallback(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    return index()
