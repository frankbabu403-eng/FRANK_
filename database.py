import sqlite3, uuid
from config import DB_PATH

class Connection(sqlite3.Connection):
    def __exit__(self,*a):
        try: return super().__exit__(*a)
        finally: self.close()

class Database:
    def connect(self):
        c = sqlite3.connect(DB_PATH, timeout=30, factory=Connection)
        c.row_factory = sqlite3.Row
        c.execute('PRAGMA journal_mode=WAL')
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=30000')
        return c

    def init(self):
        with self.connect() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT DEFAULT '', first_name TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP, suspended INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS projects(project_id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT NOT NULL, main_file TEXT NOT NULL DEFAULT 'main.py', status TEXT NOT NULL DEFAULT 'uploaded', created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(user_id) REFERENCES users(user_id));
            CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT, user_id INTEGER, kind TEXT, details TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS broadcasts(id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT DEFAULT CURRENT_TIMESTAMP, total INTEGER, sent INTEGER, failed INTEGER, cancelled INTEGER DEFAULT 0);
            ''')

    def get(self,k):
        with self.connect() as c:
            r=c.execute('SELECT value FROM settings WHERE key=?',(k,)).fetchone(); return r[0] if r else ''
    def put(self,k,v):
        with self.connect() as c: c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,v))
    def user(self, uid, username='', first_name=''):
        with self.connect() as c:
            c.execute('''INSERT INTO users(user_id,username,first_name) VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,first_name=excluded.first_name''', (uid, username or '', first_name or ''))
    def suspended(self, uid):
        with self.connect() as c:
            r=c.execute('SELECT suspended FROM users WHERE user_id=?',(uid,)).fetchone(); return bool(r and r[0])
    def set_suspended(self, uid, value):
        with self.connect() as c: c.execute('UPDATE users SET suspended=? WHERE user_id=?',(int(value),uid))
    def create_project(self, uid, name, main):
        pid=uuid.uuid4().hex[:12]
        with self.connect() as c: c.execute('INSERT INTO projects(project_id,user_id,name,main_file) VALUES(?,?,?,?)',(pid,uid,name,main))
        return pid
    def get_project(self,pid):
        with self.connect() as c:
            r=c.execute('SELECT * FROM projects WHERE project_id=?',(pid,)).fetchone(); return dict(r) if r else None
    def list_projects(self,uid):
        with self.connect() as c: return [dict(x) for x in c.execute('SELECT * FROM projects WHERE user_id=? ORDER BY created_at DESC',(uid,))]
    def all_projects(self):
        with self.connect() as c: return [dict(x) for x in c.execute('SELECT * FROM projects ORDER BY created_at DESC')]
    def count_projects(self,uid):
        with self.connect() as c: return c.execute('SELECT COUNT(*) FROM projects WHERE user_id=?',(uid,)).fetchone()[0]
    def set_status(self,pid,status):
        with self.connect() as c: c.execute('UPDATE projects SET status=?,updated_at=CURRENT_TIMESTAMP WHERE project_id=? AND status!=?',(status,pid,status))
    def delete_project(self,pid):
        with self.connect() as c: c.execute('DELETE FROM events WHERE project_id=?',(pid,)); c.execute('DELETE FROM projects WHERE project_id=?',(pid,))
    def event(self,pid,uid,kind,details=''):
        with self.connect() as c: c.execute('INSERT INTO events(project_id,user_id,kind,details) VALUES(?,?,?,?)',(pid,uid,kind,details[:4000]))
    def users(self):
        with self.connect() as c: return [dict(x) for x in c.execute('SELECT user_id,username,first_name FROM users WHERE suspended=0 ORDER BY user_id')]
    def stats(self):
        with self.connect() as c:
            return {'users':c.execute('SELECT COUNT(*) FROM users').fetchone()[0], 'projects':c.execute('SELECT COUNT(*) FROM projects').fetchone()[0], 'running':c.execute("SELECT COUNT(*) FROM projects WHERE status='running'").fetchone()[0]}
    def save_broadcast(self,total,sent,failed,cancelled=0):
        with self.connect() as c: c.execute('INSERT INTO broadcasts(total,sent,failed,cancelled) VALUES(?,?,?,?)',(total,sent,failed,cancelled))
