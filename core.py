"""Shared hosting logic. Multi-user execution requires a separately secured Docker runner."""
import shutil, tempfile, zipfile
from pathlib import Path, PurePosixPath
from config import *
from database import Database
from local_runner import LocalRunner
from runner_client import RunnerClient

db=Database(); db.init()
runner=RunnerClient() if RUNNER_MODE=='remote' else LocalRunner()

def allowed(uid): return not db.suspended(uid) and (RUNNER_MODE=='remote' or uid==OWNER_ID or db.get(f'trusted:{uid}')=='1')

def find_main(d):
    for name in ('main.py','bot.py','app.py','run.py'):
        hits=sorted(d.rglob(name),key=lambda p:len(p.parts))
        if hits: return hits[0].relative_to(d).as_posix()
    hits=sorted(d.rglob('*.py'),key=lambda p:len(p.parts))
    return hits[0].relative_to(d).as_posix() if hits else None

def add_project(uid,src,filename):
    db.user(uid)
    ext=Path(filename).suffix.lower()
    if ext not in ('.py','.zip'): raise ValueError('सिर्फ .py या .zip file भेजें।')
    if Path(src).stat().st_size>MAX_UPLOAD_MB*1024*1024: raise ValueError(f'File {MAX_UPLOAD_MB} MB से बड़ी है।')
    if db.count_projects(uid)>=MAX_PROJECTS_PER_USER: raise ValueError(f'एक यूजर अधिकतम {MAX_PROJECTS_PER_USER} projects होस्ट कर सकता है।')
    with tempfile.TemporaryDirectory() as t:
        content=Path(t)/'content'; content.mkdir()
        if ext=='.py': shutil.copy2(src,content/'main.py')
        else:
            with zipfile.ZipFile(src) as z:
                infos=z.infolist(); total=0
                for i in infos:
                    p=PurePosixPath(i.filename.replace('\\','/'))
                    if p.is_absolute() or '..' in p.parts: raise ValueError('ZIP में unsafe path है।')
                    total+=i.file_size
                    if total>MAX_ZIP_UNPACK_MB*1024*1024: raise ValueError('ZIP extract होने के बाद बहुत बड़ी है।')
                z.extractall(content)
        main=find_main(content)
        if not main: raise ValueError('कोई Python startup file नहीं मिली।')
        archive=shutil.make_archive(str(Path(t)/'project'),'zip',content)
        pid=db.create_project(uid,Path(filename).stem[:60],main)
        try:
            runner.upload(uid,pid,archive,filename,main)
            db.event(pid,uid,'upload',filename)
        except Exception:
            db.delete_project(pid); raise
    return pid

def control(uid,pid,action):
    p=db.get_project(pid)
    if not p or p['user_id']!=uid: raise ValueError('Project नहीं मिला।')
    if action=='logs': return runner.logs(uid,pid).get('logs','')
    if action=='delete': runner.delete(uid,pid); db.delete_project(pid); return 'deleted'
    if action not in ('start','stop','restart'): raise ValueError('गलत action')
    status=runner.action(action,uid,pid).get('status','unknown'); db.set_status(pid,status); db.event(pid,uid,action,status); return status

def projects(uid):
    items=db.list_projects(uid)
    for p in items:
        try:
            live=runner.status(uid,p['project_id']).get('status','unknown')
            p['status']=live; db.set_status(p['project_id'],live)
        except Exception: p['status']='unknown'
    return items

def resume():
    # Restore only projects that were recorded as running. Remote runner containers
    # are persistent on the runner host; start is idempotent there.
    for p in db.all_projects():
        if p['status']=='running':
            try:
                live=runner.status(p['user_id'],p['project_id']).get('status')
                if live not in ('running','restarting'):
                    runner.action('start',p['user_id'],p['project_id'])
            except Exception as e: db.event(p['project_id'],p['user_id'],'recovery_error',str(e))

def health():
    if RUNNER_MODE=='local': runner.health()
    else: runner._request('GET','/health')
    return '✅ Hosting service और Runner connection सही हैं।'
