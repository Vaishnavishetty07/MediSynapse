"""SQLite storage: users, patients, studies and the audit trail.

Standard library only. One connection per request (kept on flask.g), WAL mode
so readers do not block the writer. Clinical content lives in the studies table
as JSON; nothing in here is ever sent to a third party.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from flask import g

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("MEDISYNAPSE_DATA", ROOT / "data"))
UPLOADS = DATA / "uploads"
DB_PATH = Path(os.environ.get("MEDISYNAPSE_DB", DATA / "medisynapse.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  role TEXT NOT NULL CHECK(role IN ('patient','doctor','admin')),
  email TEXT NOT NULL UNIQUE COLLATE NOCASE,
  name TEXT NOT NULL,
  phone TEXT,
  password_hash TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','pending','disabled')),
  license_no TEXT, specialty TEXT, hospital TEXT,
  demo_password INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  last_login TEXT
);
CREATE TABLE IF NOT EXISTS patients(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER UNIQUE REFERENCES users(id),
  mrn TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  dob TEXT, sex TEXT, phone TEXT, email TEXT, address TEXT,
  blood_group TEXT, allergies TEXT, conditions TEXT, medications TEXT, smoking TEXT,
  emergency_name TEXT, emergency_phone TEXT,
  created_by INTEGER, created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS studies(
  id TEXT PRIMARY KEY,
  patient_id INTEGER NOT NULL REFERENCES patients(id),
  submitted_by INTEGER REFERENCES users(id),
  doctor_id INTEGER REFERENCES users(id),
  title TEXT,
  status TEXT NOT NULL DEFAULT 'pending_review' CHECK(status IN ('pending_review','in_review','finalized')),
  symptoms TEXT, age INTEGER, sex TEXT, engine TEXT,
  image_file TEXT, result TEXT,
  draft TEXT, final TEXT, finalized_at TEXT,
  created TEXT NOT NULL, updated TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS studies_patient ON studies(patient_id, created);
CREATE INDEX IF NOT EXISTS studies_status ON studies(status);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, user_id INTEGER, role TEXT, action TEXT NOT NULL,
  target TEXT, detail TEXT, ip TEXT
);
CREATE INDEX IF NOT EXISTS audit_ts ON audit(ts);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA journal_mode=WAL")
    return con


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc=None):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def init_db() -> sqlite3.Connection:
    con = connect()
    con.executescript(SCHEMA)
    con.commit()
    return con


def one(con, sql, args=()):
    r = con.execute(sql, args).fetchone()
    return dict(r) if r else None


def rows(con, sql, args=()):
    return [dict(r) for r in con.execute(sql, args).fetchall()]


def audit(con, user, action: str, target: str = "", detail: str = "", ip: str = ""):
    con.execute("INSERT INTO audit(ts,user_id,role,action,target,detail,ip) VALUES (?,?,?,?,?,?,?)",
                (now(), (user or {}).get("id"), (user or {}).get("role"), action, str(target)[:80], str(detail)[:300], ip[:64]))


def next_mrn(con) -> str:
    n = con.execute("SELECT COALESCE(MAX(id),0)+1 FROM patients").fetchone()[0]
    return f"MS-{100000 + n}"


def public_user(u: dict) -> dict:
    return {k: u.get(k) for k in ("id", "role", "email", "name", "phone", "status", "license_no", "specialty", "hospital",
                                  "created", "last_login")}
