import os, re, json, hmac, hashlib, time
from urllib.parse import parse_qsl
from fastapi import FastAPI, Request, HTTPException, UploadFile, File, Form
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
def index(path:str=""):
    return (Path(__file__).parent/"index.html").read_text(encoding="utf-8")

@app.get("/health")
def health():
    return {"ok":True}

def user_id(request):
    user=verify_init_data(request.headers.get("X-Telegram-Init-Data",""))
    if not user: raise HTTPException(401,"Bot के अंदर से Mini App खोलें")
    uid=int(user["id"]); core.db.user(uid, user.get('username',''), user.get('first_name',''))
    if not core.allowed(uid): raise HTTPException(403,"Hosting access उपलब्ध नहीं है")
    return uid

@app.get("/api/link")
def api_link(request:Request):
    user_id(request)
    import httpx
    try: name=httpx.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getMe",timeout=10).json()["result"]["username"]
    except Exception: raise HTTPException(502,"Link नहीं बन पाया")
    return {"link":f"https://t.me/{name}?start=app"}

@app.get("/api/projects")
def api_projects(request:Request):
    uid=user_id(request); items=core.projects(uid)
    from features import missing_keys
    for p in items:
        p["missing"]=missing_keys(uid,p["project_id"])
        p["info"]=json.loads(core.db.setting(f"scan:{p['project_id']}") or "{}")
    return {"projects":items,"limit":str(core.max_projects_for(uid)),"account":core.db.setting(f"acct:{uid}")}

@app.post("/api/account")
def api_account(request:Request,body:dict):
    uid=user_id(request); name=str(body.get("name","")).strip()[:30]
    if not name: raise HTTPException(400,"नाम लिखें")
    core.db.set_setting(f"acct:{uid}",name); return {"ok":True}

@app.post("/api/repo")
def api_repo(request:Request,body:dict):
    uid=user_id(request)
    m=re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?",str(body.get("url","")).strip())
    if not m: raise HTTPException(400,"GitHub link गलत है")
    try: return {"id":core.add_repo(uid,*m.groups(),"HEAD")}
    except Exception as e: raise HTTPException(400,str(e))

@app.post("/api/env/{pid}")
def api_env(pid:str,request:Request,body:dict):
    uid=user_id(request); p=core.db.get_project(pid)
    if not p or p["user_id"]!=uid: raise HTTPException(404,"Project नहीं मिला")
    for line in str(body.get("text","")).splitlines():
        k,eq,v=line.partition("=")
        if eq and k.strip() and v.strip(): core.db.set_env(uid,k.strip(),v.strip(),pid)
    return {"ok":True}

@app.get("/api/check")
def api_check(request:Request):
    user_id(request)
    try: return {"message":core.health()}
    except Exception as e: raise HTTPException(500,str(e))

@app.get("/api/projects/{pid}/live")
def api_live(pid:str,request:Request):
    uid=user_id(request); p=core.db.get_project(pid)
    if not p or p["user_id"]!=uid: raise HTTPException(404,"Project नहीं मिला")
    try:
        return {"status":core.runner.status(uid,pid).get("status","unknown"),
                "logs":core.runner.logs(uid,pid).get("logs","")[-4000:]}
    except Exception as e: raise HTTPException(502,str(e))

@app.post("/api/upload")
def api_upload(request:Request,file:UploadFile=File(...),token:str=Form("")):
    uid=user_id(request); name=Path(file.filename or "main.py").name
    with tempfile.TemporaryDirectory() as t:
        path=Path(t)/name
        path.write_bytes(file.file.read(MAX_UPLOAD_MB*1024*1024+1))
        token=token.strip()
        if token and not core.TOKEN_RE.fullmatch(token): raise HTTPException(400,"Bot token का format गलत है")
        if token and token==BOT_TOKEN: raise HTTPException(400,"Hosting bot का token नहीं, अपने bot का token डालें")
        try:
            pid=core.add_project(uid,path,name,token)
            from features import missing_keys
            need=missing_keys(uid,pid)
            status=None if need else core.control(uid,pid,"start")
            return {"id":pid,"missing":need,"status":status}
        except Exception as e: raise HTTPException(400,str(e))

@app.post("/api/projects/{pid}/{action}")
def api_control(pid:str,action:str,request:Request):
    uid=user_id(request)
    try: return {"result":core.control(uid,pid,action)}
    except Exception as e: raise HTTPException(400,str(e))

@app.get("/{path:path}",response_class=HTMLResponse)
def any_page(path:str):
    if path.startswith("api/"): raise HTTPException(404,"Not found")
    return index()
