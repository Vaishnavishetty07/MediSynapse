"""Business rules: studies, doctor review, and the final report.

The rule the whole platform leans on lives in `build_final`: a finding reaches
the report only if the doctor agreed with it, edited it, or added it. Findings
the doctor disagreed with are left out of the report body.
"""
from __future__ import annotations

import base64
import json
import re
from datetime import date, datetime

from . import db, pipeline, rag, vision
from .db import UPLOADS, now, one, rows

EXTRA_LABELS = {
    "covid19": "COVID-19 pneumonia",
    "bacterial": "Bacterial pneumonia",
    "viral": "Viral pneumonia (non-COVID)",
}
LABELS = {**vision.LABELS, **EXTRA_LABELS}
SEVERITIES = ("mild", "moderate", "marked")
ACTIONS = ("agree", "disagree", "edit")
DISCLAIMER = ("This report supports clinical decision-making and is not a substitute for a clinician's judgement. "
              "Findings listed under the doctor's review were accepted, edited or added by the signing doctor. "
              "AI confidence scores are model output and are not diagnoses.")

PATIENT_FIELDS = ("name", "dob", "sex", "phone", "email", "address", "blood_group", "allergies", "conditions", "medications",
                  "smoking", "emergency_name", "emergency_phone")
LIMITS = {"name": 80, "dob": 10, "sex": 1, "phone": 24, "email": 120, "address": 200, "blood_group": 4, "allergies": 400,
          "conditions": 600, "medications": 600, "smoking": 20, "emergency_name": 80, "emergency_phone": 24}


# ------------------------------------------------------------------ patients
def clean_patient(body: dict, partial: bool = False) -> dict:
    out = {}
    for k in PATIENT_FIELDS:
        if k not in body:
            continue
        v = body[k]
        v = "" if v is None else str(v).strip()
        if len(v) > LIMITS[k]:
            raise ValueError(f"{k.replace('_', ' ').capitalize()} is too long (limit {LIMITS[k]} characters).")
        out[k] = v
    if "name" in out and len(out["name"]) < 2:
        raise ValueError("Enter the patient's full name.")
    if not partial and "name" not in out:
        raise ValueError("Enter the patient's full name.")
    if out.get("dob"):
        try:
            d = datetime.strptime(out["dob"], "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("Date of birth must look like 1985-03-27.")
        if d > date.today() or d.year < 1900:
            raise ValueError("Date of birth is not valid.")
    if out.get("sex") and out["sex"].upper() not in ("M", "F", "O"):
        raise ValueError("Sex must be M, F or O.")
    if out.get("sex"):
        out["sex"] = out["sex"].upper()
    if out.get("email") and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", out["email"]):
        raise ValueError("That email address does not look right.")
    if out.get("blood_group") and out["blood_group"].upper() not in ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"):
        raise ValueError("Blood group must be one of A+, A-, B+, B-, AB+, AB-, O+, O-.")
    if out.get("blood_group"):
        out["blood_group"] = out["blood_group"].upper()
    return out


def age_from_dob(dob: str | None, on: date | None = None):
    if not dob:
        return None
    try:
        d = datetime.strptime(dob, "%Y-%m-%d").date()
    except ValueError:
        return None
    on = on or date.today()
    a = on.year - d.year - ((on.month, on.day) < (d.month, d.day))
    return a if 0 < a < 120 else None


def insert_patient(con, fields: dict, user_id=None, created_by=None) -> int:
    t = now()
    cols = ["user_id", "mrn", "created_by", "created", "updated"] + list(fields)
    vals = [user_id, db.next_mrn(con), created_by, t, t] + list(fields.values())
    cur = con.execute(f"INSERT INTO patients({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    return cur.lastrowid


def update_patient(con, pid: int, fields: dict):
    if not fields:
        return
    sets = ",".join(f"{k}=?" for k in fields) + ",updated=?"
    con.execute(f"UPDATE patients SET {sets} WHERE id=?", list(fields.values()) + [now(), pid])


# ------------------------------------------------------------------- studies
def create_study(con, patient: dict, submitter: dict, raw: bytes, filename: str, text: str, age, sex,
                 live: bool = False, title: str = "", created: str | None = None) -> dict:
    """Run the pipeline and store the study. Raises ValueError for an unreadable image."""
    result = pipeline.run(raw, filename, text, age, sex, live)
    data_uri = result.pop("image")
    png = base64.b64decode(data_uri.split(",", 1)[1])
    sid = result["id"]
    (UPLOADS / f"{sid}.png").write_bytes(png)
    t = created or now()
    result["created"] = t
    con.execute(
        "INSERT INTO studies(id,patient_id,submitted_by,title,status,symptoms,age,sex,engine,image_file,result,created,updated) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid, patient["id"], submitter["id"], (title or "Chest X-ray")[:80], "pending_review", text, age, sex,
         result["engine"]["name"], f"{sid}.png", json.dumps(result), t, t))
    return one(con, "SELECT * FROM studies WHERE id=?", (sid,))


def load(study: dict) -> dict:
    """Decode the JSON columns of a studies row."""
    s = dict(study)
    s["result"] = json.loads(s["result"]) if s.get("result") else None
    s["draft"] = json.loads(s["draft"]) if s.get("draft") else None
    s["final"] = json.loads(s["final"]) if s.get("final") else None
    return s


def summary(con, s: dict) -> dict:
    """Light row for lists: no clinical content beyond the headline."""
    doc = one(con, "SELECT name FROM users WHERE id=?", (s["doctor_id"],)) if s.get("doctor_id") else None
    out = {"id": s["id"], "patient_id": s["patient_id"], "title": s["title"], "status": s["status"], "created": s["created"],
           "finalized_at": s["finalized_at"], "doctor": doc["name"] if doc else None, "engine": s["engine"]}
    if s["status"] == "finalized" and s.get("final"):
        f = json.loads(s["final"]) if isinstance(s["final"], str) else s["final"]
        out["headline"] = [x["label"] for x in f["findings"]] or ["No significant abnormality"]
    return out


# -------------------------------------------------------------------- review
def shown_findings(result: dict) -> list:
    return [f for f in result["findings"] if f["state"] != "not seen"]


def clean_review(result: dict, body: dict) -> dict:
    """Validate a doctor's draft. Raises ValueError with a message the doctor can act on."""
    ids = {f["id"] for f in shown_findings(result)}
    decisions = {}
    for fid, d in (body.get("decisions") or {}).items():
        if fid not in ids:
            raise ValueError(f"Unknown finding {fid}.")
        if not isinstance(d, dict) or d.get("action") not in ACTIONS:
            raise ValueError("Each decision must be agree, disagree or edit.")
        item = {"action": d["action"], "note": str(d.get("note", ""))[:600]}
        if d["action"] == "edit":
            e = d.get("edit") or {}
            key = str(e.get("key", ""))
            if key not in LABELS:
                raise ValueError("Choose a condition from the list when editing a finding.")
            sev = str(e.get("severity", "")).lower()
            if sev not in SEVERITIES:
                raise ValueError("Severity must be mild, moderate or marked.")
            loc = str(e.get("location", "")).strip()[:80]
            if not loc:
                raise ValueError("Enter a location when editing a finding.")
            item["edit"] = {"key": key, "label": LABELS[key], "severity": sev, "location": loc}
        decisions[fid] = item
    manual = []
    for m in (body.get("manual") or [])[:10]:
        key = str(m.get("key", ""))
        if key not in LABELS:
            raise ValueError("Choose a condition for the finding you are adding.")
        sev = str(m.get("severity", "")).lower()
        loc = str(m.get("location", "")).strip()[:80]
        if sev not in SEVERITIES or not loc:
            raise ValueError("An added finding needs a severity and a location.")
        manual.append({"key": key, "label": LABELS[key], "severity": sev, "location": loc, "note": str(m.get("note", ""))[:600]})
    return {"decisions": decisions, "manual": manual, "impression": str(body.get("impression", ""))[:3000].strip(),
            "plan": str(body.get("plan", ""))[:2000].strip()}


def pending_decisions(result: dict, draft: dict | None) -> list:
    done = (draft or {}).get("decisions", {})
    return [f["label"] for f in shown_findings(result) if f["id"] not in done]


def _history(result: dict) -> dict:
    sig = result["signals"]
    present = [{"label": s["label"], "duration": s.get("duration_text")} for s in sig if s["present"]]
    absent = [s["label"].replace("No ", "", 1) if s["label"].startswith("No ") else s["label"] for s in sig if not s["present"]]
    return {"text": result["patient"]["text"], "present": present, "absent": absent}


def build_final(study: dict, patient: dict, doctor: dict | None, draft: dict | None, finalized: bool) -> dict:
    """Assemble the report from the AI result and the doctor's decisions.

    Only agreed, edited and manually added findings are included. Anything the
    doctor disagreed with, or has not decided yet, is left out.
    """
    result, draft = study["result"], draft or {"decisions": {}, "manual": [], "impression": "", "plan": ""}
    evidence = result.get("evidence", {})
    items, status_by_key = [], {}
    for f in shown_findings(result):
        d = draft["decisions"].get(f["id"])
        if not d or d["action"] == "disagree":
            if d:
                status_by_key.setdefault(f["key"], "Not accepted")
            continue
        edited = d["action"] == "edit"
        e = d.get("edit", {})
        key = e.get("key", f["key"])
        refs = evidence.get(f["key"], {}).get("cards", []) if key == f["key"] else rag.for_key(key)
        sub = f.get("subtype")
        item = {
            "id": f["id"], "key": key, "label": e.get("label", f["label"]), "location": e.get("location", f["location"]),
            "severity": e.get("severity", f["severity"]), "source": "edited" if edited else "ai",
            "doctor_status": "Edited by doctor" if edited else "Agreed by doctor",
            "ai_score": f["score"], "ai_label": f["label"], "bbox": f["bbox"], "note": d.get("note", ""),
            "references": refs[:4],
        }
        if f.get("ctr"):
            item["ctr"] = f["ctr"]
        if sub and not edited and key in ("pneumonia", "consolidation", "lung_opacity", "infiltration"):
            top = sub["probs"][0]
            item["pattern_estimate"] = {"label": top["label"], "share": top["share"],
                                        "source": "trained model" if sub["source"] == "model" else "pattern-based estimate"}
        items.append(item)
        status_by_key[f["key"]] = "Edited" if edited else "Agreed"
    for i, m in enumerate(draft["manual"]):
        items.append({"id": f"m{i + 1}", "key": m["key"], "label": m["label"], "location": m["location"], "severity": m["severity"],
                      "source": "manual", "doctor_status": "Added by doctor", "ai_score": None, "ai_label": None, "bbox": None,
                      "note": m.get("note", ""), "references": rag.for_key(m["key"])[:4]})
    for n, it in enumerate(items):
        it["letter"] = chr(65 + n) if n < 26 else str(n + 1)

    table = []
    for r in result.get("class_scores", []):
        row = {"key": r["key"], "label": r["label"], "group": r.get("group"), "assessed": r["assessed"], "score": r["score"]}
        row["decision"] = status_by_key.get(r["key"], "")
        table.append(row)

    refs, seen = [], set()
    for it in items:
        for c in it["references"]:
            if c["id"] not in seen:
                seen.add(c["id"])
                refs.append(c)

    p = patient
    return {
        "version": 1, "study_id": study["id"], "finalized": finalized,
        "finalized_at": study.get("finalized_at") if finalized else None,
        "patient": {"name": p["name"], "mrn": p["mrn"], "dob": p.get("dob"), "age": study.get("age"), "sex": study.get("sex") or p.get("sex"),
                    "phone": p.get("phone"), "blood_group": p.get("blood_group"), "allergies": p.get("allergies"),
                    "conditions": p.get("conditions"), "medications": p.get("medications"), "smoking": p.get("smoking")},
        "study": {"title": study["title"], "created": study["created"], "engine": result["engine"]},
        "history": _history(result), "findings": items, "class_table": table, "references": refs,
        "impression": draft.get("impression", ""), "plan": draft.get("plan", ""),
        "doctor": ({"name": doctor["name"], "license_no": doctor.get("license_no"), "specialty": doctor.get("specialty"),
                    "hospital": doctor.get("hospital")} if doctor else None),
        "disclaimer": DISCLAIMER + (" The image findings in this run came from a demo engine that is not a trained model."
                                    if result["engine"]["kind"] == "heuristic" else ""),
    }


def finalize(con, study_row: dict, doctor: dict) -> dict:
    s = load(study_row)
    if s["status"] == "finalized":
        raise ValueError("This report has already been finalized.")
    draft = s["draft"]
    if not draft:
        raise ValueError("Review the findings before finalizing.")
    todo = pending_decisions(s["result"], draft)
    if todo:
        raise ValueError("Agree, disagree or edit every finding first. Still open: " + ", ".join(todo) + ".")
    if not draft["impression"]:
        raise ValueError("Write your final impression before finalizing.")
    patient = one(con, "SELECT * FROM patients WHERE id=?", (s["patient_id"],))
    t = now()
    s["finalized_at"] = t
    final = build_final(s, patient, doctor, draft, True)
    con.execute("UPDATE studies SET status='finalized', final=?, finalized_at=?, doctor_id=?, updated=? WHERE id=?",
                (json.dumps(final), t, doctor["id"], t, s["id"]))
    return final
