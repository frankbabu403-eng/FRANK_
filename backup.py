"""Backup to the pinned message of the logger channel; restores after a disk wipe."""
import asyncio, hashlib, io, logging, sqlite3, tempfile, zipfile
from pathlib import Path
from config import DATA_DIR, DB_PATH
import core
NAME='frank_backup.zip'
state={'safe':False,'hash':None}
def channel(): return core.db.get('logger') or core.LOGGER_CHANNEL_ID
def files():
    return sorted(p for p in (DATA_DIR/'projects').rglob('*') if p.is_file() and '.deps' not in p.parts and p.name not in ('.log','.pid') and '__pycache__' not in p.parts)
def fingerprint():
    with core.db.connect() as c: h=hashlib.sha256('\n'.join(c.iterdump()).encode())
    for p in files(): h.update(f'{p}{p.stat().st_mtime_ns}'.encode())
    return h.hexdigest()
def build():
    buf=io.BytesIO()
    with tempfile.TemporaryDirectory() as t, zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        copy=Path(t)/'db'
        src,dst=core.db.connect(),sqlite3.connect(copy)
        src.backup(dst); src.close(); dst.close()
        z.write(copy,DB_PATH.name)
        for p in files(): z.write(p,p.relative_to(DATA_DIR).as_posix())
    return buf.getvalue()
async def restore(bot):
    s=core.db.stats()
    if s['users'] or s['projects']: state['safe']=True; return
    if not channel(): return
    try:
        pin=(await bot.get_chat(channel())).pinned_message
        if pin and pin.document and pin.document.file_name==NAME:
            data=await (await pin.document.get_file()).download_as_bytearray()
            with zipfile.ZipFile(io.BytesIO(bytes(data))) as z, tempfile.TemporaryDirectory() as t:
                safe=[n for n in z.namelist() if n!=DB_PATH.name
                      and not n.startswith(('/', '\\')) and '..' not in n.replace('\\','/').split('/')]
                z.extractall(DATA_DIR,safe)
                src,dst=sqlite3.connect(z.extract(DB_PATH.name,t)),core.db.connect()
                src.backup(dst); src.close(); dst.close()
            core.db.init(); logging.info('backup restored')
        state['safe']=True
    except Exception as e: logging.error('restore failed, backups paused: %s',e)
async def save(bot):
    if not state['safe'] or not channel() or not core.db.stats()['users']: return
    h=await asyncio.to_thread(fingerprint)
    if h==state['hash']: return
    data=await asyncio.to_thread(build)
    if len(data)>19*1024*1024: raise RuntimeError('Backup 19 MB से बड़ा है; persistent disk लगाएँ।')
    m=await bot.send_document(channel(),data,filename=NAME,disable_notification=True)
    await bot.pin_chat_message(channel(),m.message_id,disable_notification=True)
    old=core.db.get('backup_msg'); core.db.put('backup_msg',str(m.message_id))
    state['hash']=await asyncio.to_thread(fingerprint)
    if old:
        try: await bot.delete_message(channel(),int(old))
        except Exception: pass
