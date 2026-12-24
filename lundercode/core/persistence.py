"""Persistência SQLite das sessões do LunderCode Core."""
import json, sqlite3, threading, time
from contextlib import contextmanager
from pathlib import Path

class SessionStore:
    def __init__(self, path: Path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True); self.lock=threading.RLock()
        with self._db() as db:
            db.execute("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, state TEXT NOT NULL, payload TEXT NOT NULL, updated REAL NOT NULL)")
    @contextmanager
    def _db(self):
        db=sqlite3.connect(str(self.path),timeout=10); db.row_factory=sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    def save(self, data):
        with self.lock, self._db() as db:
            db.execute("INSERT INTO sessions(id,state,payload,updated) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state,payload=excluded.payload,updated=excluded.updated",(data["id"],data["state"],json.dumps(data,ensure_ascii=False),time.time()))
    def get(self, sid):
        with self._db() as db: row=db.execute("SELECT payload FROM sessions WHERE id=?",(sid,)).fetchone()
        return json.loads(row[0]) if row else None
    def list(self, limit=50):
        with self._db() as db: rows=db.execute("SELECT payload FROM sessions ORDER BY updated DESC LIMIT ?",(limit,)).fetchall()
        return [json.loads(r[0]) for r in rows]
