"""Durable local handoff between short-lived hook processes and the host."""
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import time
import uuid

from .adapters import Signal


def connect(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(directory / "activity.sqlite3", timeout=1)
    db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, observed REAL, payload TEXT, awake REAL, epoch TEXT)")
    columns={row[1] for row in db.execute("PRAGMA table_info(events)")}
    for name,kind in (("awake","REAL"),("epoch","TEXT")):
        if name not in columns:
            try:db.execute(f"ALTER TABLE events ADD COLUMN {name} {kind}")
            except sqlite3.OperationalError as error:
                if "duplicate column name" not in str(error):db.close();raise
    db.execute("CREATE TABLE IF NOT EXISTS identity (id INTEGER PRIMARY KEY, generation TEXT)")
    if not db.execute("SELECT 1 FROM identity WHERE id=1").fetchone():
        db.execute("INSERT OR IGNORE INTO identity VALUES (1, ?)", (uuid.uuid4().hex,))
    return db


def enqueue(directory, signal, ingress=None):
    with closing(connect(directory)) as db, db:
        payload = asdict(signal)
        if not signal.command_key:
            payload.pop("command_key")
        if not signal.progress_kind:
            for name in ("progress_done", "progress_total", "progress_kind"):
                payload.pop(name)
        db.execute("INSERT INTO events(observed,payload,awake,epoch) VALUES (?,?,?,?)",
                   (time.time(), json.dumps(payload),(ingress or {}).get("awake"),(ingress or {}).get("epoch")))


def drain(directory, habitat):
    # Only the host drains. Its JSON checkpoint advances atomically with the session.
    with closing(connect(directory)) as db:
        generation, = db.execute("SELECT generation FROM identity").fetchone()
        db.commit()
        while True:
            rows = db.execute("SELECT id,observed,payload,awake,epoch FROM events ORDER BY id LIMIT 64").fetchall()
            if not rows:
                return
            for number, observed, payload, awake, epoch in rows:
                extra={"ingress":{"awake":awake,"epoch":epoch}} if epoch else {}
                habitat.apply(Signal(**json.loads(payload)), (generation, number), observed,**extra)
            with db:
                db.execute("DELETE FROM events WHERE id <= ?", (rows[-1][0],))


def pending(directory):
    if not (directory/"activity.sqlite3").exists():return False
    with closing(connect(directory)) as db:
        return db.execute("SELECT 1 FROM events LIMIT 1").fetchone() is not None
