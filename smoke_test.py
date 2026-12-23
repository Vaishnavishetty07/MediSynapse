"""End-to-end check on a throwaway database: python smoke_test.py"""
import io
import json
import os
import re
import sys
import tempfile
import zlib

_tmp = tempfile.mkdtemp(prefix="medisynapse_test_")
os.environ["MEDISYNAPSE_DATA"] = _tmp
os.environ["MEDISYNAPSE_SECRET"] = "test-secret"

import numpy as np  # noqa: E402

from app import create_app  # noqa: E402
from evaluate import bleu, iobb  # noqa: E402
from medisynapse import clinical_nlp, embeddings, models, phantom, pipeline, rag, seed, symptoms  # noqa: E402

app = create_app()
ok = True


def check(name, cond):
    global ok
    ok &= bool(cond)
    print(("PASS  " if cond else "FAIL  ") + name)


class Client:
    """A browser stand-in: keeps the cookie and sends the CSRF header like the real front end."""
    def __init__(self):
        self.c = app.test_client()

    def _h(self):
        return {"X-CSRF-Token": self.c.get("/api/csrf").get_json()["token"]}

    def get(self, url):
        return self.c.get(url)

    def post(self, url, body=None, form=None):
        return self.c.post(url, data=form, headers=self._h()) if form is not None else self.c.post(url, json=body or {}, headers=self._h())

    def put(self, url, body):
        return self.c.put(url, json=body, headers=self._h())

    def patch(self, url, body):
        return self.c.patch(url, json=body, headers=self._h())

    def login(self, role):
        email, pw, _ = seed.DEMO[role]
        return self.post("/api/auth/login", {"role": role, "email": email, "password": pw})


# ------------------------------------------------------------------ pipeline
for sid, want in {"normal": set(), "pneumonia": {"pneumonia"}, "heart_failure": {"cardiomegaly", "edema", "effusion"}, "nodule": {"nodule"}}.items():
    s = phantom.SAMPLES[sid]
    j = pipeline.run(phantom.sample_png(sid), f"{sid}.png", s["symptoms"], s["age"], s["sex"])
    got = {f["key"] for f in j["findings"] if f["state"] == "present"}
    check(f"{sid}: findings {sorted(got)}", got == want)
    check(f"{sid}: heatmaps drawn", all(f["heatmap"] for f in j["findings"] if f["state"] != "not seen"))
    check(f"{sid}: every class has a score row", len(j["class_scores"]) >= 10)
s = phantom.SAMPLES["covid"]
j = pipeline.run(phantom.sample_png("covid"), "covid.png", s["symptoms"], s["age"], s["sex"])
air = [f for f in j["findings"] if f.get("subtype")]
check("covid sample: airspace finding is labelled COVID-19, not bacterial", air and air[0]["subtype"]["top"] == "covid19")
s = phantom.SAMPLES["pneumonia"]
j = pipeline.run(phantom.sample_png("pneumonia"), "p.png", s["symptoms"], s["age"], s["sex"])
air = [f for f in j["findings"] if f.get("subtype")]
check("pneumonia sample: airspace finding is bacterial, not COVID-19", air and air[0]["subtype"]["top"] == "bacterial")

# ---------------------------------------------------------------- negation
NEG = {
    "No fever, no cough.": {"fever": False, "cough": False},
    "Denies fever or chills. Has a cough.": {"fever": False, "cough": True},
    "Cough but no fever.": {"fever": False, "cough": True},
    "Fever for 3 days, no cough.": {"fever": True, "cough": False},
    "Afebrile. Dry cough for a week.": {"fever": False, "cough": True},
    "Without fever, with cough.": {"fever": False, "cough": True},
    "No history of fever.": {"fever": False},
    "Patient reports fever and productive cough.": {"fever": True, "cough": True},
}
for text, want in NEG.items():
    got = {s.id: s.present for s in symptoms.parse(text).signals}
    check(f"negation: {text!r}", all(got.get(k) is v for k, v in want.items()))

# ------------------------------------------------------------- web platform
anon = Client()
check("landing page served", b"MediSynapse" in anon.get("/").data and b"type=\"module\"" in anon.get("/").data)
check("status endpoint is public", anon.get("/api/status").status_code == 200)
check("API refuses a POST without the CSRF header", app.test_client().post("/api/auth/login", json={}).status_code == 403)
check("patient data needs a sign-in", anon.get("/api/patient/dashboard").status_code == 401)
check("wrong role is refused", Client().post("/api/auth/login", {"role": "doctor", "email": seed.DEMO["patient"][0], "password": seed.DEMO["patient"][1]}).status_code == 401)
pend = Client().post("/api/auth/login", {"role": "doctor", "email": "dr.mehta@medisynapse.demo", "password": "Demo-Doctor-2026"})
check("unapproved doctor cannot sign in", pend.status_code == 403)
check("demo accounts are offered while demo passwords are unchanged", set(anon.get("/api/demo-accounts").get_json()) == {"admin", "doctor", "patient"})

pat, doc, adm = Client(), Client(), Client()
check("patient signs in", pat.login("patient").status_code == 200)
check("doctor signs in", doc.login("doctor").status_code == 200)
check("admin signs in", adm.login("admin").status_code == 200)
check("patient cannot open doctor pages", pat.get("/api/doctor/queue").status_code == 403)
check("doctor cannot open admin pages", doc.get("/api/admin/users").status_code == 403)
check("admin cannot read studies", adm.get("/api/doctor/queue").status_code == 403)

dash = pat.get("/api/patient/dashboard").get_json()
check("patient sees only their own studies", dash["counts"]["total"] == 2 and dash["counts"]["reports"] == 1)
check("patient profile saves and rejects bad blood group",
      pat.put("/api/patient/profile", {"allergies": "Penicillin, peanuts"}).status_code == 200 and pat.put("/api/patient/profile", {"blood_group": "Z"}).status_code == 400)
r = pat.post("/api/patient/studies", form={"sample_id": "covid", "symptoms": phantom.SAMPLES["covid"]["symptoms"], "title": "Check"})
check("patient uploads an X-ray", r.status_code == 201)
sid = r.get_json()["id"]
det = pat.get(f"/api/studies/{sid}").get_json()
check("patient sees no AI result before the doctor signs", det.get("awaiting_review") and "result" not in det and "report" not in det)
check("patient cannot download an unsigned PDF", pat.get(f"/api/studies/{sid}/report.pdf").status_code == 409)

other = Client()
other.post("/api/auth/register/patient", {"name": "Second Person", "email": "second@example.com", "password": "abcdefg1", "dob": "1990-01-01", "sex": "M"})
other.post("/api/auth/login", {"role": "patient", "email": "second@example.com", "password": "abcdefg1"})
check("another patient cannot open this study", other.get(f"/api/studies/{sid}").status_code == 404 and other.get(f"/api/studies/{sid}/image.png").status_code == 404)

full = doc.get(f"/api/studies/{sid}").get_json()
shown = [f for f in full["result"]["findings"] if f["state"] != "not seen"]
check("doctor sees the AI result, all-class scores and the patient's previous study", shown and len(full["result"]["class_scores"]) >= 10 and len(full["previous"]) == 2)
check("finalize is refused before every finding is decided", doc.post(f"/api/studies/{sid}/finalize", {"decisions": {}, "impression": "x"}).status_code == 409)
check("an edit without a location is refused", doc.put(f"/api/studies/{sid}/draft", {"decisions": {shown[0]["id"]: {"action": "edit", "edit": {"key": "covid19", "severity": "mild", "location": ""}}}}).status_code == 400)
check("an unknown condition is refused", doc.put(f"/api/studies/{sid}/draft", {"decisions": {shown[0]["id"]: {"action": "edit", "edit": {"key": "nope", "severity": "mild", "location": "x"}}}}).status_code == 400)

# approved findings only: edit the first, reject the rest, add one manually
dec = {shown[0]["id"]: {"action": "edit", "note": "peripheral pattern", "edit": {"key": "covid19", "severity": "moderate", "location": "both lungs, peripheral"}}}
for f in shown[1:]:
    dec[f["id"]] = {"action": "disagree", "note": "not convincing"}
body = {"decisions": dec, "manual": [{"key": "effusion", "severity": "mild", "location": "left costophrenic angle", "note": "small"}],
        "impression": "COVID-19 pneumonia pattern. Small left effusion.", "plan": "Isolate."}
check("draft saves", doc.put(f"/api/studies/{sid}/draft", body).status_code == 200)
pv = doc.get(f"/api/studies/{sid}/preview").get_json()
labels = [f["label"] for f in pv["findings"]]
check("report contains the edited and added findings", labels == ["COVID-19 pneumonia", "Pleural effusion"])
rejected = [f["label"] for f in shown[1:]]
check("report leaves out every rejected finding", not any(r in labels for r in rejected))
check("report includes patient details, confidence table, references and impression",
      pv["patient"]["name"] == "Aisha Khan" and len(pv["class_table"]) >= 10 and pv["references"] and pv["impression"].startswith("COVID"))
check("every reference opens a real link", all(c["url"].startswith("https://") for c in pv["references"]))
check("confidence table marks the doctor's decision", any(r["decision"] == "Edited" for r in pv["class_table"]))
fin = doc.post(f"/api/studies/{sid}/finalize", body)
check("doctor signs the report", fin.status_code == 200 and fin.get_json()["report"]["finalized"])
check("a signed report cannot be edited", doc.put(f"/api/studies/{sid}/draft", body).status_code == 409)
check("the patient can now read the signed report", [f["label"] for f in pat.get(f"/api/studies/{sid}").get_json()["report"]["findings"]] == labels)
for who, cl in (("doctor", doc), ("patient", pat)):
    r = cl.get(f"/api/studies/{sid}/report.pdf")
    check(f"{who} downloads the PDF", r.status_code == 200 and r.data[:5] == b"%PDF-" and len(r.data) > 5000)

# doctor approval workflow
users = adm.get("/api/admin/users?status=pending").get_json()
check("admin sees the pending doctor", [u["email"] for u in users] == ["dr.mehta@medisynapse.demo"])
check("admin approves the doctor", adm.patch(f"/api/admin/users/{users[0]['id']}", {"action": "approve"}).status_code == 200)
check("approved doctor can sign in", Client().post("/api/auth/login", {"role": "doctor", "email": "dr.mehta@medisynapse.demo", "password": "Demo-Doctor-2026"}).status_code == 200)
r = Client().post("/api/auth/register/doctor", {"name": "Dr New", "email": "new@clinic.org", "password": "abcdefg1", "license_no": "REG-1234"})
check("doctor registration is pending", r.status_code == 201 and Client().post("/api/auth/login", {"role": "doctor", "email": "new@clinic.org", "password": "abcdefg1"}).status_code == 403)
check("admin can disable an account", adm.patch(f"/api/admin/users/{[u for u in adm.get('/api/admin/users?role=doctor').get_json() if u['email']=='new@clinic.org'][0]['id']}", {"action": "reject"}).status_code == 200)
check("audit log records activity", any(a["action"] == "report_finalized" for a in adm.get("/api/admin/audit").get_json()))
check("change password rejects a weak one", pat.post("/api/auth/password", {"current": seed.DEMO["patient"][1], "new": "short"}).status_code == 400)
check("symptom preview shows present and absent", (lambda j: [p["label"] for p in j["absent"]] == ["Fever"] and [p["label"] for p in j["present"]] == ["Cough"])(
    doc.post("/api/parse-symptoms", {"text": "Cough but no fever"}).get_json()))
bad = doc.post(f"/api/doctor/patients/{full['patient']['id']}/studies", form={"image": (io.BytesIO(b"not an image"), "x.png")})
check("corrupt file rejected cleanly", bad.status_code == 422)

# -------------------------------------------------------- utilities and NLP
check("BLEU of identical text is 1", abs(bleu("a b c d e", "a b c d e") - 1) < 1e-6)
check("IoBB full overlap is 1", abs(iobb([0, 0, .5, .5], [0, 0, 1, 1]) - 1) < 1e-9)


def stub(texts):
    out = np.zeros((len(texts), 512), np.float32)
    for i, t in enumerate(texts):
        for w in re.findall(r"[a-z]+", t.lower()):
            out[i, zlib.crc32(w.encode()) % 512] += 1
    return out


# A stand-in encoder proves the wiring and logic, not the quality of a real biomedical model.
embeddings.set_encoder(embeddings.Encoder("stub-encoder", stub))
reader = clinical_nlp.SemanticReader(embeddings.get_encoder(), threshold=0.4)
r = symptoms.parse("He is struggling to breathe at rest.", reader=reader)
check("language model finds a paraphrased symptom", any(s.id == "dyspnea" and s.present and s.source == "model" for s in r.signals))
r = symptoms.parse("She denies struggling to breathe.", reader=reader)
check("language model respects negation", not any(s.id == "dyspnea" and s.present for s in r.signals))
ev = rag.retrieve({"key": "effusion", "label": "Pleural effusion", "location": "left lung base", "severity": "moderate"}, ["Orthopnoea"])
check("hybrid retrieval runs with an encoder", ev["mode"] == "hybrid" and len(ev["cards"]) > 0)
embeddings.set_encoder(None)
ev = rag.retrieve({"key": "effusion", "label": "Pleural effusion", "location": "left lung base", "severity": "moderate"}, [])
check("keyword fallback without an encoder", ev["mode"] == "keyword" and len(ev["cards"]) > 0)
check("every retrieved card links to its source", all(c["url"].startswith("https://") for c in ev["cards"]))
res = adm.post("/api/evaluate", {"mode": "demo", "n": 12}).get_json()
check("metrics API returns scores and heatmaps", {"micro", "macro", "per_class", "gallery"} <= set(res) and len(res["gallery"]) > 0)
check("metrics API rejects folders outside the project", adm.post("/api/evaluate", {"mode": "folder", "folder": "../.."}).status_code == 400)
check("metrics API is admin only", doc.post("/api/evaluate", {"mode": "demo"}).status_code == 403)
from import_iu_cxr import weak_labels  # noqa: E402
w = weak_labels("No pleural effusion or pneumothorax. Right lower lobe consolidation. Mild cardiomegaly.")
check("importer: negated findings stay 0, present findings are 1", w["effusion"] == 0 and w["pneumothorax"] == 0 and w["consolidation"] == 1 and w["cardiomegaly"] == 1)
print("\nAll checks passed." if ok else "\nSome checks FAILED.")
sys.exit(0 if ok else 1)
