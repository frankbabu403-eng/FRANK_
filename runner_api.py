"""Private Docker runner API. Deploy only on a trusted Linux VPS with Docker.
Never expose Docker socket to the public internet. Put this API behind TLS/firewall.
"""
import os, re, io, zipfile, shutil, secrets, subprocess, shlex
from pathlib import Path, PurePosixPath
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from pydantic import BaseModel
import docker

TOKEN=os.getenv("RUNNER_API_TOKEN","")
ROOT=Path(os.getenv("RUNNER_DATA","/srv/frank-runner")).resolve()
ROOT.mkdir(parents=True,exist_ok=True)
IMAGE=os.getenv("RUNNER_IMAGE","python:3.11-slim")
MEMORY=os.getenv("PROJECT_MEMORY","256m")
CPU=float(os.getenv("PROJECT_CPU","0.5"))
PIDS=int(os.getenv("PROJECT_PIDS","128"))
app=FastAPI(title="Frank Hosting Runner",docs_url=None,redoc_url=None)
client=docker.from_env()

def auth(value):
    if not TOKEN or not secrets.compare_digest(value or "",f"Bearer {TOKEN}"):
        raise HTTPException(401,"Unauthorized")
def proj(uid,pid):
    if not str(uid).isdigit() or not re.fullmatch(r"[a-f0-9]{12}",pid): raise HTTPException(400,"Invalid project")
    return ROOT/str(uid)/pid
def container(uid,pid):
    try: return client.containers.get(f"fh-{uid}-{pid}")
    except docker.errors.NotFound: return None

class Owner(BaseModel):
    user_id:int
    env:dict = {}

@app.get("/health")
def health(): return {"ok":True,"service":"frank-runner"}

@app.post("/v1/projects/upload")
async def upload(authorization:str=Header(default=""),user_id:int=Form(...),project_id:str=Form(...),
                 name:str=Form(...),main_file:str=Form(...),file:UploadFile=File(...)):
    auth(authorization); dest=proj(user_id,project_id)
    if dest.exists(): raise HTTPException(409,"Project exists")
    if not main_file or PurePosixPath(main_file).is_absolute() or ".." in PurePosixPath(main_file).parts: raise HTTPException(400,"Invalid startup file")
    data=await file.read(20*1024*1024+1)
    if len(data)>20*1024*1024: raise HTTPException(413,"Upload exceeds 20 MB")
    tmp=ROOT/"tmp"; tmp.mkdir(exist_ok=True); zpath=tmp/f"{project_id}.zip"; zpath.write_bytes(data)
    dest.mkdir(parents=True)
    try:
        total=0
        with zipfile.ZipFile(zpath) as z:
            for i in z.infolist():
                p=PurePosixPath(i.filename.replace("\\","/"))
                if p.is_absolute() or ".." in p.parts: raise ValueError("Unsafe ZIP path")
                total+=i.file_size
                if total>100*1024*1024: raise ValueError("Expanded archive too large")
            z.extractall(dest)
        startup=(dest/main_file).resolve()
        if not startup.is_relative_to(dest.resolve()) or not startup.is_file(): raise ValueError("Startup file missing")
        (dest/".frank-main").write_text(main_file, encoding="utf-8")
    except Exception as e:
        shutil.rmtree(dest,ignore_errors=True); raise HTTPException(400,str(e))
    finally: zpath.unlink(missing_ok=True)
    return {"ok":True,"project_id":project_id,"status":"uploaded"}

@app.post("/v1/projects/{pid}/{action}")
def control(pid:str,action:str,body:Owner,authorization:str=Header(default="")):
    auth(authorization); d=proj(body.user_id,pid)
    if not d.is_dir(): raise HTTPException(404,"Project not found")
    c=container(body.user_id,pid)
    if action=="stop":
        if c: c.stop(timeout=5)
        return {"status":"stopped"}
    if action not in ("start","restart"): raise HTTPException(404,"Unknown action")
    if c:
        try:
            c.reload()
            if c.status == "running" and action == "start": return {"status":"running","container":c.name}
            if c.status != "running": c.remove(force=True)
            elif action == "restart": c.remove(force=True)
        except docker.errors.APIError: pass
    marker=d/".frank-main"
    # main file is saved as a plain marker at upload time in production-compatible form
    main=(d/"main.py")
    if marker.exists(): main=d/marker.read_text().strip()
    if not main.is_file(): 
        candidates=[d/x for x in ("main.py","bot.py","app.py","run.py") if (d/x).is_file()]
        if not candidates: raise HTTPException(400,"No startup file found")
        main=candidates[0]
    main=main.resolve()
    if not main.is_relative_to(d.resolve()): raise HTTPException(400,"Invalid startup file")
    rel=main.relative_to(d.resolve()).as_posix()
    quoted=shlex.quote(rel)
    req=main.parent/"requirements.txt"
    if not req.is_file() and (d/"requirements.txt").is_file(): req=d/"requirements.txt"
    cmd=(f"python -m pip install --disable-pip-version-check --no-cache-dir --target=/tmp/sitepkgs -r {shlex.quote(req.relative_to(d.resolve()).as_posix())} && "
         f"PYTHONPATH=/tmp/sitepkgs python -u {quoted}") if req.is_file() else f"python -u {quoted}"
    env={str(k):str(v) for k,v in (body.env or {}).items()
         if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", str(k))}
    try:
        c=client.containers.run(IMAGE,["sh","-lc",cmd],name=f"fh-{body.user_id}-{pid}",detach=True,
          working_dir="/work",volumes={str(d):{"bind":"/work","mode":"rw"}},
          network_disabled=False,environment=env,mem_limit=MEMORY,nano_cpus=int(CPU*1e9),pids_limit=PIDS,
          read_only=True,user="10001:10001",cap_drop=["ALL"],
          security_opt=["no-new-privileges:true"],tmpfs={"/tmp":"rw,noexec,nosuid,size=256m,mode=1777"},
          restart_policy={"Name":"on-failure","MaximumRetryCount":3},labels={"managed_by":"frank-hosting","owner":str(body.user_id)})
        return {"status":"running","container":c.name}
    except Exception as e: raise HTTPException(500,str(e)[:500])

@app.get("/v1/projects/{pid}/status")
def status(pid:str,user_id:int,authorization:str=Header(default="")):
    auth(authorization); c=container(user_id,pid)
    if not c: return {"status":"stopped"}
    c.reload()
    state = c.attrs.get("State", {})
    status = c.status
    if status == "exited": status = "finished" if int(state.get("ExitCode", 1)) == 0 else "crashed"
    return {"status":status}

@app.get("/v1/projects/{pid}/logs")
def logs(pid:str,user_id:int,authorization:str=Header(default="")):
    auth(authorization); c=container(user_id,pid)
    if not c: return {"logs":"Container not found"}
    return {"logs":c.logs(tail=100,timestamps=True).decode("utf-8","replace")}

@app.delete("/v1/projects/{pid}")
def delete(pid:str,user_id:int,authorization:str=Header(default="")):
    auth(authorization); c=container(user_id,pid)
    if c:
        try: c.remove(force=True)
        except docker.errors.APIError: pass
    shutil.rmtree(proj(user_id,pid),ignore_errors=True)
    return {"ok":True}
