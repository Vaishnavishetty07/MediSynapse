"""Demo accounts and example studies, created once on an empty database.

Every demo account is flagged so the sign-in pages can show its password and
the admin can see it still has the shared demo password. Turn this off by
setting MEDISYNAPSE_SEED=0 before the first start.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from . import db, phantom, service
from .db import now, one

DEMO = {
    "admin": ("admin@medisynapse.demo", "Demo-Admin-2026", "Priya Nair"),
    "doctor": ("dr.rao@medisynapse.demo", "Demo-Doctor-2026", "Dr. Arjun Rao"),
    "patient": ("aisha@medisynapse.demo", "Demo-Patient-2026", "Aisha Khan"),
}


def _ago(days: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")


def _user(con, role, email, name, pw, status="active", **extra):
    cur = con.execute(
        "INSERT INTO users(role,email,name,password_hash,status,license_no,specialty,hospital,demo_password,created) VALUES (?,?,?,?,?,?,?,?,1,?)",
        (role, email, name, generate_password_hash(pw), status, extra.get("license_no"), extra.get("specialty"),
         extra.get("hospital"), now()))
    return one(con, "SELECT * FROM users WHERE id=?", (cur.lastrowid,))


def _auto_review(st: dict, agree_all=True):
    """A draft that agrees with every shown finding (used for the example finalized report)."""
    res = st["result"]
    return {"decisions": {f["id"]: {"action": "agree", "note": ""} for f in service.shown_findings(res)},
            "manual": [], "impression": "", "plan": ""}


def run(con) -> bool:
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return False
    a_e, a_p, a_n = DEMO["admin"]
    d_e, d_p, d_n = DEMO["doctor"]
    p_e, p_p, p_n = DEMO["patient"]
    admin = _user(con, "admin", a_e, a_n, a_p)
    doc = _user(con, "doctor", d_e, d_n, d_p, license_no="MCI-48213", specialty="Radiology", hospital="City General Hospital")
    _user(con, "doctor", "dr.mehta@medisynapse.demo", "Dr. Sana Mehta", "Demo-Doctor-2026", status="pending",
          license_no="MCI-77120", specialty="Pulmonology", hospital="Riverside Clinic")
    pu = _user(con, "patient", p_e, p_n, p_p)
    pid = service.insert_patient(con, {
        "name": p_n, "dob": "1980-03-10", "sex": "F", "phone": "+91 98765 43210", "email": p_e,
        "address": "14 Lake View Road, Pune", "blood_group": "B+", "allergies": "Penicillin", "conditions": "Mild asthma",
        "medications": "Salbutamol inhaler as needed", "smoking": "Never", "emergency_name": "Imran Khan",
        "emergency_phone": "+91 98765 11122"}, user_id=pu["id"], created_by=pu["id"])
    # walk-in patients registered by the doctor
    w1 = service.insert_patient(con, {"name": "Ramesh Patel", "dob": "1959-05-10", "sex": "M", "phone": "+91 90000 11111",
                                      "smoking": "Former"}, created_by=doc["id"])
    w2 = service.insert_patient(con, {"name": "Meera Iyer", "dob": "1954-04-02", "sex": "F", "phone": "+91 90000 22222",
                                      "conditions": "Hypertension"}, created_by=doc["id"])
    con.commit()

    def study(patient_id, sample, days_ago, title, by, text=None):
        s = phantom.SAMPLES[sample]
        p = one(con, "SELECT * FROM patients WHERE id=?", (patient_id,))
        row = service.create_study(con, p, by, phantom.sample_png(sample), f"{sample}.png", text or s["symptoms"],
                                   service.age_from_dob(p["dob"]), p["sex"], False, title, created=_ago(days_ago))
        return service.load(row), p

    # 1) finalized report for the demo patient, 45 days ago (so the history view has something to show)
    st, p = study(pid, "pneumonia", 45, "Chest X-ray, fever and cough", pu,
                  text=("46 year old woman with 4 days of fever up to 39 C, productive cough with yellow sputum, shortness of breath "
                        "on stairs and right-sided pleuritic chest pain. No haemoptysis. Never smoked."))
    draft = _auto_review(st)
    draft["impression"] = ("Right lower zone airspace opacity in keeping with community-acquired pneumonia, as suggested by the "
                           "fever and productive cough. No pleural effusion. Advise antibiotic treatment and a follow-up film in 6 weeks.")
    draft["plan"] = "Oral antibiotics per local guideline. Review if not improving in 48 to 72 hours. Repeat chest X-ray in 6 weeks."
    con.execute("UPDATE studies SET draft=? WHERE id=?", (json.dumps(draft), st["id"]))
    row = one(con, "SELECT * FROM studies WHERE id=?", (st["id"],))
    final = service.finalize(con, row, doc)
    fin_at = _ago(44.9)
    final["finalized_at"] = fin_at
    con.execute("UPDATE studies SET final=?, finalized_at=?, updated=? WHERE id=?", (json.dumps(final), fin_at, fin_at, st["id"]))

    # 2) waiting for review: the demo patient's newer film
    study(pid, "covid", 1, "Chest X-ray, loss of smell", pu)
    # 3) queue items from walk-in patients; one is part-way through review
    st2, _ = study(w1, "nodule", 0.5, "Chest X-ray, persistent cough", doc)
    study(w2, "heart_failure", 0.2, "Chest X-ray, breathlessness", doc)
    d2 = _auto_review(st2)
    first = next(iter(d2["decisions"]), None)
    d2["decisions"] = {first: d2["decisions"][first]} if first else {}
    con.execute("UPDATE studies SET draft=?, status='in_review', doctor_id=? WHERE id=?", (json.dumps(d2), doc["id"], st2["id"]))
    db.audit(con, admin, "seed", "demo data", "", "")
    con.commit()
    return True
