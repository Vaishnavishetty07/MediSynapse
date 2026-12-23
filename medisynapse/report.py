"""Turn fused findings, symptom signals and retrieved evidence into a draft report."""
from __future__ import annotations

ACTIONS = {
    "pneumonia": "Assess severity (CURB-65 or PSI), review oxygen saturation and decide on the care setting.",
    "consolidation": "Correlate with fever and inflammatory markers. If it does not clear, arrange follow-up imaging.",
    "effusion": "Confirm with ultrasound. Sample a unilateral or unexplained effusion; treat the cause of a transudate first.",
    "cardiomegaly": "Check the projection, compare with earlier films, and consider echocardiography.",
    "edema": "Review fluid status, natriuretic peptide and echocardiography.",
    "nodule": "Compare with earlier imaging and arrange a CT to characterise it.",
    "mass": "Arrange urgent CT and follow the suspected-cancer pathway.",
    "pneumothorax": "Measure the rim, check for breathlessness, and follow the pneumothorax pathway.",
}


def sentence(f: dict) -> str:
    key, loc, sev = f["key"], f["location"], f["severity"]
    loc = loc if loc.startswith("both") or loc == "not localised" else f"the {loc}"
    lead = {"present": "There is", "possible": "There may be"}.get(f["state"], "There is a low likelihood of")
    if key == "cardiomegaly":
        ctr = f" (estimated cardiothoracic ratio {f['ctr']:.2f})" if f.get("ctr") else ""
        return f"{lead} {sev} cardiomegaly{ctr}."
    if key == "nodule":
        return f"{lead} a {sev} nodule in {loc}."
    if key == "edema":
        return f"{lead} {sev} pulmonary oedema, with the changes centred on the hila."
    base = f"{lead} {sev} {f['label'].lower()} in {loc}"
    sub = f.get("subtype")
    if sub and key in ("pneumonia", "consolidation", "lung_opacity", "infiltration"):
        how = "trained model" if sub["source"] == "model" else "pattern-based estimate"
        top = sub["probs"][0]
        if top["key"] == "covid19":
            return f"{base}, most compatible with COVID-19 ({how}; confirm with a PCR or antigen test)."
        if top["key"] == "viral":
            return f"{base}, a pattern more typical of viral pneumonia ({how})."
        return f"{base}, a pattern more typical of bacterial pneumonia ({how})."
    return f"{base}."


def build(findings: list, sym, evidence: dict, discordance: list, engine) -> dict:
    shown = [f for f in findings if f["state"] != "not seen"]
    lines = [sentence(f) for f in shown] or ["No finding crosses the reporting threshold on this film."]

    sym_bits = [s.label.lower() for s in sym.signals if s.present]
    neg_bits = [s.label.lower() for s in sym.signals if not s.present]
    who = []
    if sym.age:
        who.append(f"{sym.age}-year-old")
    if sym.sex:
        who.append({"F": "woman", "M": "man"}.get(sym.sex, "patient"))
    history = " ".join(who) if who else "Patient"
    if sym_bits:
        history += f" with {', '.join(sym_bits[:6])}"
    if neg_bits:
        history += f"; no {', '.join(neg_bits[:4])}"
    history += "."

    checks = []
    for f in shown[:4]:
        if f["key"] in ACTIONS:
            checks.append({"finding": f["label"], "action": ACTIONS[f["key"]]})

    caveat = ("Draft decision support, not a diagnosis. A clinician must review the film, confirm each finding and decide "
              "what to do.")
    if engine.kind == "heuristic":
        caveat += (" This run used the demo engine, which is a rule-based placeholder and not a trained model, so its "
                   "image findings carry no clinical weight.")
    return {
        "history": history,
        "impression": lines,
        "checks": checks,
        "discordance": discordance,
        "flags": sym.flags,
        "caveat": caveat,
    }
