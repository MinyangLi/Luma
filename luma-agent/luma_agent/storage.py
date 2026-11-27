import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


class Store:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS decisions (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL, request_id TEXT NOT NULL,
                input TEXT NOT NULL, response TEXT NOT NULL, state TEXT NOT NULL,
                UNIQUE(user_id, request_id)
            );
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL,
                data TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS user_documents ON documents(user_id, kind);
            CREATE TABLE IF NOT EXISTS events (
                user_id TEXT NOT NULL, event_id TEXT NOT NULL, input TEXT NOT NULL,
                response TEXT NOT NULL, PRIMARY KEY(user_id, event_id)
            );
            CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, data TEXT NOT NULL);
        """)
        self.db.commit()

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            yield

    def documents(self, user_id, kind=None):
        sql = "SELECT data FROM documents WHERE user_id=?"
        args = [user_id]
        if kind:
            sql += " AND kind=?"
            args.append(kind)
        sql += " ORDER BY created_at DESC, rowid DESC"
        return [json.loads(row[0]) for row in self.db.execute(sql, args)]

    def save_document(self, value):
        self.db.execute("INSERT OR REPLACE INTO documents VALUES (?,?,?,?,?)",
                        (value["id"], value["user_id"], value["kind"], encode(value), value["created_at"]))

    def decision(self, decision_id, user_id):
        row = self.db.execute("SELECT * FROM decisions WHERE id=? AND user_id=?", (decision_id, user_id)).fetchone()
        if row:
            return {**dict(row), "input": json.loads(row["input"]), "response": json.loads(row["response"])}

    def close(self):
        self.db.close()
