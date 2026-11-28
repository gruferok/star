"""Stage-D isolated queue. Provider invocation is injected, never imported."""
import json
import math
import os
from pathlib import Path
import sqlite3
import tempfile
import uuid
from contextlib import contextmanager

KINDS = {'выжимка', 'гипотезы', 'сито', 'разметка', 'черновик'}


class RouterQueue:
    def __init__(self, database):
        if not str(database).strip() or str(database) == ':memory:':
            raise ValueError('persistent SQLite file required')
        self.database = str(database)
        with self.transaction() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS isolated_router_jobs(
              id INTEGER PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL,
              model TEXT NOT NULL, payload TEXT NOT NULL, max_tokens INTEGER NOT NULL,
              status TEXT NOT NULL DEFAULT 'pending', result_path TEXT, error TEXT);
            CREATE TABLE IF NOT EXISTS isolated_router_usage(
              model TEXT NOT NULL, day TEXT NOT NULL, calls INTEGER NOT NULL,
              PRIMARY KEY(model,day));
            CREATE TABLE IF NOT EXISTS isolated_router_requests(
              model TEXT NOT NULL, at REAL NOT NULL, tokens INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS isolated_router_pending ON isolated_router_jobs(status,model,id);
            CREATE INDEX IF NOT EXISTS isolated_router_rate ON isolated_router_requests(model,at);
            ''')

    def connect(self):
        db = sqlite3.connect(self.database, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def transaction(self):
        db = self.connect()
        try:
            with db:
                yield db
        finally:
            db.close()

    def enqueue(self, *, project, kind, model, payload, max_tokens):
        if (kind not in KINDS or not isinstance(model,str) or not model.strip()
                or '\n' in model or '\r' in model or type(max_tokens) is not int or max_tokens < 1
                or not Path(project).is_absolute()):
            raise ValueError('invalid job')
        project = str(Path(project).resolve())
        with self.transaction() as db:
            cur = db.execute('INSERT INTO isolated_router_jobs(project,kind,model,payload,max_tokens) VALUES(?,?,?,?,?)',
                             (project, kind, model, json.dumps(payload, ensure_ascii=False, allow_nan=False), max_tokens))
            return cur.lastrowid

    def run_one(self, *, client, access, model, day, now, daily_limit, external_used,
                rpm, tpm, reserve_pct=20):
        """day comes from quota provider (10:00 Moscow boundary), not local date.

        max_tokens MUST bound input+output, and client must enforce that budget.
        external_used excludes this queue's ledger. Failed requests consume a
        reservation conservatively. Unknown outcomes are not auto-retried.
        """
        if (not isinstance(day,str) or not day.strip() or not isinstance(model,str) or not model
                or not isinstance(now,(int,float)) or isinstance(now,bool) or not math.isfinite(now) or any(type(x) is not int or x < 0 for x in
                (daily_limit, external_used, rpm, tpm)) or type(reserve_pct) is not int or not 20 <= reserve_pct <= 100):
            raise ValueError('invalid quota snapshot')
        access = tuple(access)
        if any(not Path(p).is_absolute() for p in access):
            raise ValueError('absolute access paths required')
        access = {str(Path(p).resolve()) for p in access}
        db = self.connect()
        try:
            db.execute('BEGIN IMMEDIATE')
            jobs = db.execute("SELECT * FROM isolated_router_jobs WHERE status='pending' AND model=? ORDER BY id", (model,)).fetchall()
            job = next((j for j in jobs if j['project'] in access), None)
            if job is None:
                db.rollback()
                return None
            row = db.execute('SELECT calls FROM isolated_router_usage WHERE model=? AND day=?', (model, day)).fetchone()
            own = row['calls'] if row else 0
            recent = db.execute('SELECT COUNT(*),COALESCE(SUM(tokens),0) FROM isolated_router_requests WHERE model=? AND at>?', (model, now-60)).fetchone()
            if (external_used + own + 1 > daily_limit*(100-reserve_pct)//100
                    or recent[0] >= rpm or recent[1] + job['max_tokens'] > tpm):
                db.rollback()
                return None
            db.execute("UPDATE isolated_router_jobs SET status='running' WHERE id=?", (job['id'],))
            db.execute('INSERT INTO isolated_router_usage VALUES(?,?,1) ON CONFLICT(model,day) DO UPDATE SET calls=calls+1', (model, day))
            db.execute('INSERT INTO isolated_router_requests VALUES(?,?,?)', (model, now, job['max_tokens']))
            db.commit()
        finally:
            db.close()
        try:
            inbox = Path(job['project']) / '.claude' / 'office' / 'router-inbox'
            # Reject existing symlinks: untrusted model must never steer output paths.
            for parent in (Path(job['project']), *inbox.parents, inbox):
                if parent.is_symlink():
                    raise ValueError('symlink in inbox path')
            result = client(model=model, payload=json.loads(job['payload']), max_tokens=job['max_tokens'])
            if not isinstance(result, str):
                raise ValueError('client must return text')
            inbox.mkdir(parents=True, exist_ok=True)
            target = inbox / f"job-{job['id']}-{uuid.uuid4().hex}.md"
            fd, temporary = tempfile.mkstemp(dir=inbox, prefix='.job-')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                    stream.write(f"# Роутер, перепроверить\n\nМодель: {model}\nВид: {job['kind']}\n\n{result}\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, target)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            with self.transaction() as db:
                db.execute("UPDATE isolated_router_jobs SET status='done', result_path=? WHERE id=?", (str(target), job['id']))
            return job['id']
        except Exception as exc:
            with self.transaction() as db:
                db.execute("UPDATE isolated_router_jobs SET status='failed',error=? WHERE id=?", (str(exc), job['id']))
            raise

    def jobs(self):
        with self.transaction() as db:
            return [dict(r) for r in db.execute('SELECT * FROM isolated_router_jobs ORDER BY id')]
