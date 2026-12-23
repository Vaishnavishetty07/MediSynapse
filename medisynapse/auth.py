"""Sign-in, sign-up, sessions, CSRF protection and role checks."""
from __future__ import annotations

import re
import secrets
import time
from functools import wraps

from flask import Blueprint, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, service
from .db import audit, get_db, now, one

bp = Blueprint("auth", __name__, url_prefix="/api")

ROLES = ("patient", "doctor", "admin")
_attempts: dict = {}
WINDOW, MAX_TRIES = 600, 8


def err(msg: str, code: int = 400):
    return jsonify({"error": msg}), code


def client_ip() -> str:
    return request.remote_addr or ""


def check_password_rules(pw: str, email: str = ""):
    if len(pw) < 8:
        raise ValueError("Use at least 8 characters for the password.")
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise ValueError("The password needs at least one letter and one number.")
    if email and pw.lower() == email.lower():
        raise ValueError("The password cannot be the same as the email address.")
    if len(pw) > 128:
        raise ValueError("That password is too long.")


def current_user():
    if "user" in g:
        return g.user
    g.user = None
    uid = session.get("uid")
    if uid:
        u = one(get_db(), "SELECT * FROM users WHERE id=?", (uid,))
        if u and u["status"] == "active":
            g.user = u
        else:
            session.clear()
    return g.user


def login_required(*roles):
    def deco(fn):
        @wraps(fn)
        def inner(*a, **kw):
            u = current_user()
            if not u:
                return err("Sign in to continue.", 401)
            if roles and u["role"] not in roles:
                return err("Your account does not have access to this.", 403)
            return fn(*a, **kw)
        return inner
    return deco


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


@bp.before_app_request
def csrf_guard():
    if request.method in ("GET", "HEAD", "OPTIONS") or not request.path.startswith("/api/"):
        return None
    sent = request.headers.get("X-CSRF-Token", "")
    want = session.get("csrf", "")
    if not want or not secrets.compare_digest(sent, want):
        return err("Your session expired. Reload the page and try again.", 403)
    return None


def throttled(key: str) -> bool:
    t = time.time()
    _attempts[key] = [x for x in _attempts.get(key, []) if t - x < WINDOW]
    return len(_attempts[key]) >= MAX_TRIES


@bp.get("/csrf")
def csrf():
    return jsonify({"token": csrf_token()})


@bp.get("/me")
def me():
    u = current_user()
    if not u:
        return jsonify({"user": None, "csrf": csrf_token()})
    return jsonify({"user": {**db.public_user(u), "demo_password": bool(u["demo_password"])}, "csrf": csrf_token()})


@bp.post("/auth/login")
def login():
    body = request.get_json(silent=True) or {}
    role = str(body.get("role", ""))
    email = str(body.get("email", "")).strip().lower()
    pw = str(body.get("password", ""))
    if role not in ROLES or not email or not pw:
        return err("Enter your email and password.")
    key = f"{client_ip()}|{email}"
    if throttled(key):
        return err("Too many attempts. Wait a few minutes and try again.", 429)
    con = get_db()
    u = one(con, "SELECT * FROM users WHERE email=?", (email,))
    ok = bool(u) and u["role"] == role and check_password_hash(u["password_hash"], pw)
    if not ok:
        _attempts.setdefault(key, []).append(time.time())
        audit(con, None, "login_failed", email, role, client_ip())
        con.commit()
        # same message whichever part was wrong, so the form does not reveal which accounts exist
        return err(f"That email and password do not match a {role} account.", 401)
    if u["status"] == "pending":
        return err("Your account is waiting for administrator approval. You will be able to sign in once it is approved.", 403)
    if u["status"] == "disabled":
        return err("This account has been disabled. Contact your administrator.", 403)
    _attempts.pop(key, None)
    session.clear()
    session.permanent = True
    session["uid"] = u["id"]
    csrf_token()
    con.execute("UPDATE users SET last_login=? WHERE id=?", (now(), u["id"]))
    audit(con, u, "login", "", "", client_ip())
    con.commit()
    return jsonify({"user": {**db.public_user(u), "demo_password": bool(u["demo_password"])}, "csrf": session["csrf"]})


@bp.post("/auth/logout")
def logout():
    u = current_user()
    if u:
        audit(get_db(), u, "logout", "", "", client_ip())
        get_db().commit()
    session.clear()
    return jsonify({"ok": True, "csrf": csrf_token()})


def _new_user(con, role, email, name, pw, status, phone="", extra=None):
    check_password_rules(pw, email)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 120:
        raise ValueError("That email address does not look right.")
    if len(name.strip()) < 2 or len(name) > 80:
        raise ValueError("Enter your full name.")
    if one(con, "SELECT id FROM users WHERE email=?", (email,)):
        raise ValueError("An account with this email already exists.")
    extra = extra or {}
    cur = con.execute(
        "INSERT INTO users(role,email,name,phone,password_hash,status,license_no,specialty,hospital,created) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (role, email, name.strip(), phone.strip()[:24], generate_password_hash(pw), status,
         extra.get("license_no"), extra.get("specialty"), extra.get("hospital"), now()))
    return cur.lastrowid


@bp.post("/auth/register/patient")
def register_patient():
    b = request.get_json(silent=True) or {}
    email = str(b.get("email", "")).strip().lower()
    con = get_db()
    try:
        prof = service.clean_patient({k: b.get(k) for k in ("name", "dob", "sex", "phone")})
        if str(b.get("password", "")) != str(b.get("confirm", b.get("password", ""))):
            raise ValueError("The two passwords do not match.")
        uid = _new_user(con, "patient", email, prof["name"], str(b.get("password", "")), "active", prof.get("phone", ""))
        prof["email"] = email
        service.insert_patient(con, prof, user_id=uid, created_by=uid)
    except ValueError as exc:
        con.rollback()
        return err(str(exc))
    audit(con, {"id": uid, "role": "patient"}, "register", email, "patient", client_ip())
    con.commit()
    return jsonify({"ok": True, "message": "Your account is ready. Sign in to continue."}), 201


@bp.post("/auth/register/doctor")
def register_doctor():
    b = request.get_json(silent=True) or {}
    email = str(b.get("email", "")).strip().lower()
    con = get_db()
    try:
        lic = str(b.get("license_no", "")).strip()[:40]
        if len(lic) < 4:
            raise ValueError("Enter your medical registration number.")
        spec = str(b.get("specialty", "")).strip()[:60]
        hosp = str(b.get("hospital", "")).strip()[:100]
        if str(b.get("password", "")) != str(b.get("confirm", b.get("password", ""))):
            raise ValueError("The two passwords do not match.")
        uid = _new_user(con, "doctor", email, str(b.get("name", "")), str(b.get("password", "")), "pending",
                        str(b.get("phone", "")), {"license_no": lic, "specialty": spec, "hospital": hosp})
    except ValueError as exc:
        con.rollback()
        return err(str(exc))
    audit(con, {"id": uid, "role": "doctor"}, "register_request", email, "doctor", client_ip())
    con.commit()
    return jsonify({"ok": True, "message": "Request received. An administrator will verify your registration and approve your account."}), 201


@bp.post("/auth/password")
@login_required()
def change_password():
    b = request.get_json(silent=True) or {}
    u = current_user()
    if not check_password_hash(u["password_hash"], str(b.get("current", ""))):
        return err("Your current password is not right.", 400)
    try:
        check_password_rules(str(b.get("new", "")), u["email"])
    except ValueError as exc:
        return err(str(exc))
    con = get_db()
    con.execute("UPDATE users SET password_hash=?, demo_password=0 WHERE id=?", (generate_password_hash(str(b["new"])), u["id"]))
    audit(con, u, "password_changed", "", "", client_ip())
    con.commit()
    return jsonify({"ok": True})
