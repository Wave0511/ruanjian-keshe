"""SQLite transaction pattern adapted from Relink WorkbenchRepository."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Repository:
    def __init__(self, root: Path):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / 'product-agent.sqlite'
        with self.connection() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, scope TEXT NOT NULL, body TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, scope TEXT NOT NULL, body TEXT NOT NULL)')

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=20)
        try:
            with db:
                yield db
        finally:
            db.close()

    def list_documents(self, scope):
        with self.connection() as db:
            rows = db.execute('SELECT body FROM documents WHERE scope=? ORDER BY rowid DESC', (scope,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def document(self, doc_id):
        with self.connection() as db:
            row = db.execute('SELECT body FROM documents WHERE id=?', (doc_id,)).fetchone()
        if row is None:
            raise KeyError('文档不存在或已删除。')
        return json.loads(row[0])

    def add_document(self, document):
        with self.connection() as db:
            db.execute('INSERT INTO documents VALUES (?,?,?)', (document['id'], document['scope'], json.dumps(document, ensure_ascii=False)))

    def delete_document(self, doc_id):
        with self.connection() as db:
            db.execute('DELETE FROM documents WHERE id=?', (doc_id,))

    def save_run(self, run):
        with self.connection() as db:
            db.execute('INSERT INTO runs VALUES (?,?,?)', (run['id'], run['scope'], json.dumps(run, ensure_ascii=False)))

    def runs(self, scope, limit=50):
        with self.connection() as db:
            rows = db.execute('SELECT body FROM runs WHERE scope=? ORDER BY rowid DESC LIMIT ?', (scope, limit)).fetchall()
        return [json.loads(r[0]) for r in rows]
