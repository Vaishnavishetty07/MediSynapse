"""Role-based JSON API: patients, doctors, administrators and the shared study endpoints."""
from __future__ import annotations

import io
import json
import secrets

from flask import Blueprint, Response, jsonify, request, send_file
from werkzeug.security import generate_password_hash

from . import db, models, phantom, service, vision
from .auth import check_password_rules, client_ip, current_user, err, login_required
from .db import UPLOADS, audit, get_db, now, one, rows

bp = Blueprint("api", __name__, url_prefix="/api")


def _int(v, lo, hi):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


# ------------------------------------------------------------------ public
@bp.get("/status")
def status():
    eng = vision.get_engine()
    m = models.status()
    return jsonify({"engine": {"name": eng.name, "kind": eng.kind, "description": eng.description},
                    "components": m["components"], "trained": m["trained"], "total": m["total"], "version": "2.0.0"})


@bp.get("/samples")
@login_required("doctor", "patient")
def samples():
    return jsonify([{"id": k, "title": v["title"], "blurb": v["blurb"], "age": v["age"], "sex": v["sex"],
                     "symptoms": v["symptoms"], "image": f"/api/sample/{k}.png"} for k, v in phantom.SAMPLES.items()])


@bp.get("/sample/<sid>.png")
@login_required("doctor", "patient")
def sample_image(sid):
    if sid not in phantom.SAMPLES:
        return err("Unknown sample.", 404)
    return Response(phantom.sample_png(sid), mimetype="image/png")


@bp.post("/parse-symptoms")
@login_required("doctor", "patient")
def parse_symptoms():
    """Live preview of how the history text is understood, including negatives such as 'no fever'."""
    from . import clinical_nlp, symptoms
    text = str((request.get_json(silent=True) or {}).get("text", ""))[:4000]
    res = symptoms.parse(text, reader=clinical_nlp.get_reader())
    out = [{"id": s.id, "label": s.label, "present": s.present, "duration": s.duration_text, "severity": s.severity}
           for s in res.signals]
    return jsonify({"present": [s for s in out if s["present"]], "absent": [s for s in out if not s["present"]]})


# --------------------------------------------------------------- patient self
def _my_patient(u):
    return one(get_db(), "SELECT * FROM patients WHERE user_id=?", (u["id"],))


@bp.get("/patient/profile")
@login_required("patient")
def patient_profile():
    p = _my_patient(current_user())
    return jsonify({"profile": p, "age": service.age_from_dob(p.get("dob"))})


@bp.put("/patient/profile")
@login_required("patient")
def patient_profile_save():
    u, con = current_user(), get_db()
    p = _my_patient(u)
    try:
        fields = service.clean_patient(request.get_json(silent=True) or {}, partial=True)
        fields.pop("email", None)  # the sign-in email is changed by an administrator
    except ValueError as exc:
        return err(str(exc))
    service.update_patient(con, p["id"], fields)
    if "name" in fields:
        con.execute("UPDATE users SET name=? WHERE id=?", (fields["name"], u["id"]))
    if "phone" in fields:
        con.execute("UPDATE users SET phone=? WHERE id=?", (fields["phone"], u["id"]))
    audit(con, u, "profile_update", p["mrn"], ",".join(fields), client_ip())
    con.commit()
    p = _my_patient(u)
    return jsonify({"profile": p, "age": service.age_from_dob(p.get("dob"))})


def _patient_study_row(con, s):
    out = service.summary(con, s)
    out["awaiting_review"] = s["status"] != "finalized"
    return out


@bp.get("/patient/dashboard")
@login_required("patient")
def patient_dashboard():
    u, con = current_user(), get_db()
    p = _my_patient(u)
    ss = rows(con, "SELECT * FROM studies WHERE patient_id=? ORDER BY created DESC", (p["id"],))
    items = [_patient_study_row(con, s) for s in ss]
    return jsonify({"profile": p, "age": service.age_from_dob(p.get("dob")),
                    "counts": {"total": len(items), "reports": sum(1 for i in items if i["status"] == "finalized"),
                               "waiting": sum(1 for i in items if i["status"] != "finalized")},
                    "studies": items[:6]})


@bp.get("/patient/studies")
@login_required("patient")
def patient_studies():
    con = get_db()
    p = _my_patient(current_user())
    return jsonify([_patient_study_row(con, s) for s in
                    rows(con, "SELECT * FROM studies WHERE patient_id=? ORDER BY created DESC", (p["id"],))])


def _read_upload():
    """Return (raw, filename) from an uploaded file or a sample case. Raises ValueError."""
    sample = request.form.get("sample_id", "").strip()
    f = request.files.get("image")
    if f and f.filename:
        raw = f.read()
        if not raw:
            raise ValueError("That file is empty.")
        return raw, f.filename
    if sample in phantom.SAMPLES:
        return phantom.sample_png(sample), f"{sample}.png"
    raise ValueError("Add a chest X-ray or choose a sample case.")


def _submit_study(patient, submitter):
    text = request.form.get("symptoms", "")
    if len(text) > 4000:
        return err("The symptom description is limited to 4,000 characters.")
    sex = request.form.get("sex", "").strip().upper()[:1] or patient.get("sex")
    if sex not in (None, "", "M", "F"):
        sex = None
    age = _int(request.form.get("age"), 1, 119) if request.form.get("age") else service.age_from_dob(patient.get("dob"))
    if request.form.get("age") and age is None:
        return err("Age must be a whole number between 1 and 119.")
    try:
        raw, name = _read_upload()
        con = get_db()
        s = service.create_study(con, patient, submitter, raw, name, text, age, sex or None,
                                 request.form.get("live") == "1", request.form.get("title", "Chest X-ray").strip())
    except ValueError as exc:
        get_db().rollback()
        return err(str(exc), 422)
    audit(con, submitter, "study_created", s["id"], patient["mrn"], client_ip())
    con.commit()
    return jsonify({"id": s["id"], "status": s["status"]}), 201


@bp.post("/patient/studies")
@login_required("patient")
def patient_new_study():
    u = current_user()
    return _submit_study(_my_patient(u), u)


# --------------------------------------------------------------------- doctor
def _patient_card(con, p):
    n = con.execute("SELECT COUNT(*) FROM studies WHERE patient_id=?", (p["id"],)).fetchone()[0]
    last = con.execute("SELECT MAX(created) FROM studies WHERE patient_id=?", (p["id"],)).fetchone()[0]
    return {"id": p["id"], "mrn": p["mrn"], "name": p["name"], "dob": p.get("dob"), "sex": p.get("sex"),
            "age": service.age_from_dob(p.get("dob")), "phone": p.get("phone"), "studies": n, "last_study": last}


def _queue_row(con, s):
    p = one(con, "SELECT name,mrn FROM patients WHERE id=?", (s["patient_id"],))
    r = service.summary(con, s)
    r.update(patient=p["name"], mrn=p["mrn"])
    if s["status"] != "finalized":
        res = json.loads(s["result"])
        top = [f for f in res["findings"] if f["state"] != "not seen"]
        r["ai_headline"] = [f["label"] for f in top[:3]]
        r["decided"] = len((json.loads(s["draft"]) if s["draft"] else {}).get("decisions", {}))
        r["total_findings"] = len(top)
    return r


@bp.get("/doctor/dashboard")
@login_required("doctor")
def doctor_dashboard():
    u, con = current_user(), get_db()
    q = rows(con, "SELECT * FROM studies WHERE status!='finalized' ORDER BY created ASC")
    mine = rows(con, "SELECT * FROM studies WHERE status='finalized' AND doctor_id=? ORDER BY finalized_at DESC", (u["id"],))
    return jsonify({
        "counts": {"pending": sum(1 for s in q if s["status"] == "pending_review"),
                   "in_review": sum(1 for s in q if s["status"] == "in_review"),
                   "finalized_by_me": len(mine),
                   "patients": con.execute("SELECT COUNT(*) FROM patients").fetchone()[0]},
        "queue": [_queue_row(con, s) for s in q[:8]],
        "recent": [_queue_row(con, s) for s in mine[:5]]})


@bp.get("/doctor/queue")
@login_required("doctor")
def doctor_queue():
    con = get_db()
    st = request.args.get("status", "")
    term = request.args.get("q", "").strip().lower()
    sql, args = "SELECT s.* FROM studies s JOIN patients p ON p.id=s.patient_id WHERE 1=1", []
    if st in ("pending_review", "in_review", "finalized"):
        sql += " AND s.status=?"
        args.append(st)
    if term:
        sql += " AND (lower(p.name) LIKE ? OR lower(p.mrn) LIKE ?)"
        args += [f"%{term}%"] * 2
    sql += " ORDER BY s.created DESC LIMIT 200"
    return jsonify([_queue_row(con, s) for s in rows(con, sql, args)])


@bp.get("/doctor/patients")
@login_required("doctor")
def doctor_patients():
    con = get_db()
    term = request.args.get("q", "").strip().lower()
    sql, args = "SELECT * FROM patients", []
    if term:
        sql += " WHERE lower(name) LIKE ? OR lower(mrn) LIKE ? OR lower(COALESCE(phone,'')) LIKE ?"
        args = [f"%{term}%"] * 3
    sql += " ORDER BY name COLLATE NOCASE LIMIT 200"
    return jsonify([_patient_card(con, p) for p in rows(con, sql, args)])


@bp.post("/doctor/patients")
@login_required("doctor")
def doctor_add_patient():
    u, con = current_user(), get_db()
    try:
        f = service.clean_patient(request.get_json(silent=True) or {})
    except ValueError as exc:
        return err(str(exc))
    pid = service.insert_patient(con, f, created_by=u["id"])
    p = one(con, "SELECT * FROM patients WHERE id=?", (pid,))
    audit(con, u, "patient_created", p["mrn"], "", client_ip())
    con.commit()
    return jsonify({"id": pid, "mrn": p["mrn"]}), 201


def _patient_or_404(pid):
    return one(get_db(), "SELECT * FROM patients WHERE id=?", (pid,))


@bp.get("/doctor/patients/<int:pid>")
@login_required("doctor")
def doctor_patient(pid):
    u, con = current_user(), get_db()
    p = _patient_or_404(pid)
    if not p:
        return err("Patient not found.", 404)
    audit(con, u, "patient_opened", p["mrn"], "", client_ip())
    con.commit()
    ss = rows(con, "SELECT * FROM studies WHERE patient_id=? ORDER BY created DESC", (pid,))
    return jsonify({"profile": p, "age": service.age_from_dob(p.get("dob")), "studies": [_queue_row(con, s) for s in ss]})


@bp.put("/doctor/patients/<int:pid>")
@login_required("doctor")
def doctor_patient_save(pid):
    u, con = current_user(), get_db()
    p = _patient_or_404(pid)
    if not p:
        return err("Patient not found.", 404)
    try:
        f = service.clean_patient(request.get_json(silent=True) or {}, partial=True)
    except ValueError as exc:
        return err(str(exc))
    if p["user_id"]:
        f.pop("email", None)
    service.update_patient(con, pid, f)
    audit(con, u, "patient_update", p["mrn"], ",".join(f), client_ip())
    con.commit()
    return jsonify({"profile": _patient_or_404(pid)})


@bp.post("/doctor/patients/<int:pid>/studies")
@login_required("doctor")
def doctor_new_study(pid):
    p = _patient_or_404(pid)
    if not p:
        return err("Patient not found.", 404)
    return _submit_study(p, current_user())


# --------------------------------------------------------------------- studies
def _study_for(u, sid):
    """Return (study_row, patient) if this user may open the study, else (None, None)."""
    con = get_db()
    s = one(con, "SELECT * FROM studies WHERE id=?", (sid,))
    if not s:
        return None, None
    p = one(con, "SELECT * FROM patients WHERE id=?", (s["patient_id"],))
    if u["role"] == "doctor":
        return s, p
    if u["role"] == "patient" and p and p["user_id"] == u["id"]:
        return s, p
    return None, None


@bp.get("/studies/<sid>")
@login_required("doctor", "patient")
def study_detail(sid):
    u, con = current_user(), get_db()
    s, p = _study_for(u, sid)
    if not s:
        return err("Study not found.", 404)
    st = service.load(s)
    base = {"id": s["id"], "status": s["status"], "title": s["title"], "created": s["created"],
            "finalized_at": s["finalized_at"], "age": s["age"], "sex": s["sex"],
            "patient": {"id": p["id"], "name": p["name"], "mrn": p["mrn"]}}
    if u["role"] == "patient":
        if s["status"] != "finalized":
            return jsonify({**base, "awaiting_review": True,
                            "message": "A doctor is reviewing your X-ray. Your report appears here once it is signed."})
        return jsonify({**base, "report": st["final"]})
    audit(con, u, "study_opened", s["id"], p["mrn"], client_ip())
    con.commit()
    prev = rows(con, "SELECT id,title,created,status FROM studies WHERE patient_id=? AND id!=? ORDER BY created DESC", (p["id"], sid))
    return jsonify({**base, "result": st["result"], "draft": st["draft"], "report": st["final"],
                    "symptoms": s["symptoms"], "labels": service.LABELS, "severities": service.SEVERITIES,
                    "previous": prev, "profile": {k: p.get(k) for k in ("dob", "blood_group", "allergies", "conditions",
                                                                           "medications", "smoking")}})


@bp.get("/studies/<sid>/image.png")
@login_required("doctor", "patient")
def study_image(sid):
    s, _ = _study_for(current_user(), sid)
    if not s:
        return err("Study not found.", 404)
    path = UPLOADS / s["image_file"]
    if not path.exists():
        return err("The image file is missing.", 404)
    return send_file(path, mimetype="image/png", max_age=0)


def _doctor_of(con, st):
    return one(con, "SELECT * FROM users WHERE id=?", (st["doctor_id"],)) if st.get("doctor_id") else None


@bp.put("/studies/<sid>/draft")
@login_required("doctor")
def save_draft(sid):
    u, con = current_user(), get_db()
    s, p = _study_for(u, sid)
    if not s:
        return err("Study not found.", 404)
    if s["status"] == "finalized":
        return err("This report is finalized and can no longer be changed.", 409)
    st = service.load(s)
    try:
        draft = service.clean_review(st["result"], request.get_json(silent=True) or {})
    except ValueError as exc:
        return err(str(exc))
    draft["saved_by"], draft["saved_at"] = u["name"], now()
    con.execute("UPDATE studies SET draft=?, status='in_review', updated=? WHERE id=?", (json.dumps(draft), now(), sid))
    audit(con, u, "draft_saved", sid, f"{len(draft['decisions'])} decisions", client_ip())
    con.commit()
    open_items = service.pending_decisions(st["result"], draft)
    return jsonify({"ok": True, "saved_at": draft["saved_at"], "open": open_items})


@bp.get("/studies/<sid>/preview")
@login_required("doctor")
def preview(sid):
    """The report as it would read if finalized now: approved findings only."""
    u = current_user()
    s, p = _study_for(u, sid)
    if not s:
        return err("Study not found.", 404)
    st = service.load(s)
    if st["status"] == "finalized":
        return jsonify(st["final"])
    return jsonify(service.build_final(st, p, u, st["draft"], False))


@bp.post("/studies/<sid>/finalize")
@login_required("doctor")
def finalize(sid):
    u, con = current_user(), get_db()
    s, p = _study_for(u, sid)
    if not s:
        return err("Study not found.", 404)
    body = request.get_json(silent=True)
    if body:  # allow saving the latest edits and signing in one step
        try:
            st = service.load(s)
            draft = service.clean_review(st["result"], body)
        except ValueError as exc:
            return err(str(exc))
        if s["status"] == "finalized":
            return err("This report has already been finalized.", 409)
        draft["saved_by"], draft["saved_at"] = u["name"], now()
        con.execute("UPDATE studies SET draft=? WHERE id=?", (json.dumps(draft), sid))
        s = one(con, "SELECT * FROM studies WHERE id=?", (sid,))
    try:
        final = service.finalize(con, s, u)
    except ValueError as exc:
        con.rollback()
        return err(str(exc), 409)
    audit(con, u, "report_finalized", sid, p["mrn"], client_ip())
    con.commit()
    return jsonify({"ok": True, "report": final})


@bp.get("/studies/<sid>/report.pdf")
@login_required("doctor", "patient")
def report_pdf(sid):
    from . import pdfreport
    u, con = current_user(), get_db()
    s, p = _study_for(u, sid)
    if not s:
        return err("Study not found.", 404)
    if s["status"] != "finalized":
        return err("The report is not available until a doctor has signed it.", 409)
    st = service.load(s)
    img = UPLOADS / s["image_file"]
    pdf = pdfreport.render(st["final"], img if img.exists() else None)
    audit(con, u, "report_downloaded", sid, p["mrn"], client_ip())
    con.commit()
    name = f"MediSynapse-report-{p['mrn']}-{sid[:6]}.pdf"
    return send_file(io.BytesIO(pdf), mimetype="application/pdf", as_attachment=request.args.get("download") == "1",
                     download_name=name, max_age=0)


# ----------------------------------------------------------------------- admin
def _user_row(u):
    out = db.public_user(u)
    out["demo"] = bool(u.get("demo_password"))
    return out


@bp.get("/admin/dashboard")
@login_required("admin")
def admin_dashboard():
    con = get_db()
    c = lambda sql, a=(): con.execute(sql, a).fetchone()[0]  # noqa: E731
    return jsonify({
        "counts": {"patients": c("SELECT COUNT(*) FROM users WHERE role='patient'"),
                   "doctors": c("SELECT COUNT(*) FROM users WHERE role='doctor' AND status='active'"),
                   "pending_doctors": c("SELECT COUNT(*) FROM users WHERE role='doctor' AND status='pending'"),
                   "admins": c("SELECT COUNT(*) FROM users WHERE role='admin'"),
                   "studies": c("SELECT COUNT(*) FROM studies"),
                   "awaiting_review": c("SELECT COUNT(*) FROM studies WHERE status!='finalized'"),
                   "finalized": c("SELECT COUNT(*) FROM studies WHERE status='finalized'")},
        "pending": [_user_row(u) for u in rows(con, "SELECT * FROM users WHERE role='doctor' AND status='pending' ORDER BY created")],
        "recent_audit": rows(con, "SELECT a.*, u.name AS user_name FROM audit a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 8"),
        "daily": rows(con, "SELECT substr(created,1,10) AS day, COUNT(*) AS n FROM studies GROUP BY day ORDER BY day DESC LIMIT 14")[::-1]})


@bp.get("/admin/users")
@login_required("admin")
def admin_users():
    con = get_db()
    sql, args = "SELECT * FROM users WHERE 1=1", []
    for col in ("role", "status"):
        v = request.args.get(col, "")
        if v:
            sql += f" AND {col}=?"
            args.append(v)
    term = request.args.get("q", "").strip().lower()
    if term:
        sql += " AND (lower(name) LIKE ? OR lower(email) LIKE ?)"
        args += [f"%{term}%"] * 2
    sql += " ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, role, name COLLATE NOCASE LIMIT 300"
    return jsonify([_user_row(u) for u in rows(con, sql, args)])


@bp.post("/admin/users")
@login_required("admin")
def admin_create_user():
    from .auth import _new_user
    u, con = current_user(), get_db()
    b = request.get_json(silent=True) or {}
    role = str(b.get("role", ""))
    if role not in ("doctor", "admin"):
        return err("Create doctor or administrator accounts here. Patients register themselves.")
    pw = str(b.get("password") or "") or (secrets.token_urlsafe(9) + "7")
    try:
        uid = _new_user(con, role, str(b.get("email", "")).strip().lower(), str(b.get("name", "")), pw, "active",
                        str(b.get("phone", "")),
                        {"license_no": str(b.get("license_no", ""))[:40], "specialty": str(b.get("specialty", ""))[:60],
                         "hospital": str(b.get("hospital", ""))[:100]})
    except ValueError as exc:
        con.rollback()
        return err(str(exc))
    audit(con, u, "user_created", b.get("email", ""), role, client_ip())
    con.commit()
    return jsonify({"id": uid, "temporary_password": None if b.get("password") else pw}), 201


@bp.patch("/admin/users/<int:uid>")
@login_required("admin")
def admin_update_user(uid):
    me, con = current_user(), get_db()
    t = one(con, "SELECT * FROM users WHERE id=?", (uid,))
    if not t:
        return err("User not found.", 404)
    b = request.get_json(silent=True) or {}
    act = b.get("action")
    if uid == me["id"] and act in ("disable",):
        return err("You cannot disable your own account.")
    if act == "approve":
        if t["status"] != "pending":
            return err("This account is not waiting for approval.")
        con.execute("UPDATE users SET status='active' WHERE id=?", (uid,))
    elif act == "reject":
        if t["status"] != "pending":
            return err("Only pending requests can be rejected.")
        con.execute("DELETE FROM users WHERE id=?", (uid,))
    elif act == "disable":
        con.execute("UPDATE users SET status='disabled' WHERE id=?", (uid,))
    elif act == "enable":
        con.execute("UPDATE users SET status='active' WHERE id=?", (uid,))
    elif act == "reset_password":
        pw = secrets.token_urlsafe(9) + "7"
        con.execute("UPDATE users SET password_hash=?, demo_password=0 WHERE id=?", (generate_password_hash(pw), uid))
        audit(con, me, "password_reset", t["email"], "", client_ip())
        con.commit()
        return jsonify({"ok": True, "temporary_password": pw})
    else:
        return err("Unknown action.")
    audit(con, me, f"user_{act}", t["email"], t["role"], client_ip())
    con.commit()
    return jsonify({"ok": True})


@bp.get("/admin/audit")
@login_required("admin")
def admin_audit():
    con = get_db()
    lim = _int(request.args.get("limit"), 1, 500) or 100
    return jsonify(rows(con, "SELECT a.*, u.name AS user_name FROM audit a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT ?", (lim,)))
