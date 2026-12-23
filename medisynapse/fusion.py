"""Multimodal fusion: combine image scores with symptom signals.

Fusion works in log-odds space. The image probability is converted to a
logit, each matching symptom adds a bounded shift, and the sum is mapped
back to a probability. The split between the two contributions is kept so
the dashboard can show where each finding's score came from.
"""
from __future__ import annotations

import math

from .vision import LABELS

PRESENT, POSSIBLE = 0.60, 0.35
MAX_SYMPTOM_SHIFT = 2.0  # symptoms may nudge a finding but never override the image alone
SHOWN = ("pneumonia", "consolidation", "effusion", "cardiomegaly", "edema", "nodule", "mass",
         "pneumothorax", "atelectasis", "emphysema", "fibrosis", "infiltration", "lung_opacity",
         "pleural_thickening", "hernia", "fracture", "enlarged_cardiomediastinum", "lung_lesion")


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sigmoid(v: float) -> float:
    return 1 / (1 + math.exp(-v))


def zone_name(bbox, key: str = "") -> str:
    x0, y0, x1, y1 = bbox
    cx, cy, w = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0
    if key == "edema":
        return "both lungs, perihilar regions"
    side = "right" if cx < 0.5 else "left"
    if key == "effusion":
        return f"{side} lung base"
    band = "upper" if cy < 0.40 else "mid" if cy < 0.60 else "lower"
    if w > 0.34:
        return f"both lungs, {band} zones"
    return f"{side} {band} zone"


def severity(key: str, p: float, extent: float, extra: dict) -> str:
    if key == "cardiomegaly":
        ctr = extra.get("ctr", 0)
        return "marked" if ctr >= 0.60 else "moderate" if ctr >= 0.55 else "mild"
    if key == "nodule":
        return "small" if extent < 0.01 else "medium"
    score = 0.55 * p + 0.45 * min(extent / 0.06, 1.0)
    return "marked" if score > 0.75 else "moderate" if score > 0.5 else "mild"


def fuse(vision_out: dict, sym) -> dict:
    findings = []
    scores = {}
    for key, v in vision_out.items():
        if key.startswith("_") or key not in LABELS:
            continue
        p_img = float(v["p"])
        shifts = sym.shifts.get(key, [])
        raw = sum(s for _, s in shifts)
        shift = max(-MAX_SYMPTOM_SHIFT, min(MAX_SYMPTOM_SHIFT, raw))
        # symptoms only count for a lot when the image already leaves room for doubt
        weight = 0.5 + 0.5 * (1 - abs(2 * p_img - 1))
        li = logit(p_img)
        ls = shift * weight
        p = sigmoid(li + ls)
        scores[key] = {"score": p, "image_score": p_img, "shift": ls}
        if p < 0.12 and p_img < 0.12:
            continue
        state = "present" if p >= PRESENT else "possible" if p >= POSSIBLE else "not seen"
        if state == "not seen" and p < 0.2:
            continue
        concord = "supports" if ls > 0.25 else "conflicts" if ls < -0.25 else "neutral"
        bbox = v["bbox"]
        extent = v.get("extent", 0.0)
        findings.append({
            "key": key,
            "label": LABELS[key],
            "state": state,
            "location": "heart and mediastinum" if key == "cardiomegaly" else zone_name(bbox, key) if sum(bbox) else "not localised",
            "severity": severity(key, p, extent, v),
            "score": round(p, 3),
            "image_score": round(p_img, 3),
            "symptom_shift": round(ls, 2),
            "symptom_effect": concord,
            "symptom_reasons": [{"label": l, "shift": round(s, 2)} for l, s in sorted(shifts, key=lambda t: -abs(t[1]))[:4]],
            "bbox": [round(b, 3) for b in bbox],
            "extent": round(extent, 4),
            "ctr": round(v["ctr"], 3) if "ctr" in v else None,
            "_heat": v.get("heat"),
        })

    # consolidation and pneumonia share one image pattern. Symptoms decide which name is the useful one.
    keys = {f["key"] for f in findings}
    if {"pneumonia", "consolidation"} <= keys:
        pn = next(f for f in findings if f["key"] == "pneumonia")
        cs = next(f for f in findings if f["key"] == "consolidation")
        findings.remove(cs if pn["symptom_shift"] >= 0.5 else pn)
    findings.sort(key=lambda f: ({"present": 0, "possible": 1, "not seen": 2}[f["state"]], -f["score"]))
    return {"findings": findings, "scores": scores, "discordance": _discordance(findings, sym, vision_out)}


def _discordance(findings, sym, vision_out) -> list:
    """Cases where the history and the film disagree deserve a second look."""
    notes = []
    state = {f["key"]: f for f in findings}
    present = {s.id for s in sym.signals if s.present}

    def seen(k):
        return k in state and state[k]["state"] != "not seen"

    if {"fever", "productive_cough"} & present and not (seen("pneumonia") or seen("consolidation")):
        notes.append("The history reads like a chest infection, but the film shows no clear consolidation. "
                     "Early pneumonia can be radiographically silent.")
    if {"orthopnea", "pnd", "leg_swelling"} & present and not (seen("edema") or seen("cardiomegaly") or seen("effusion")):
        notes.append("Symptoms suggest fluid overload, but the film shows no congestion or enlarged heart. "
                     "Consider natriuretic peptides and echocardiography.")
    if "hemoptysis" in present and not (seen("nodule") or seen("mass") or seen("consolidation")):
        notes.append("Haemoptysis was reported and the film shows no focal lesion. A normal film does not exclude the "
                     "causes of haemoptysis; CT is usually the next step.")
    if "sudden_onset" in present and "chest_pain" in present and not seen("pneumothorax"):
        notes.append("Sudden chest pain was reported and no pneumothorax is flagged. Pulmonary embolism is not assessable on a plain film.")
    if seen("cardiomegaly") and not ({"dyspnea", "orthopnea", "leg_swelling", "pnd", "cardiac_hx"} & present):
        notes.append("The heart looks enlarged, but the history has no cardiac symptoms. Check projection (AP films magnify "
                     "the heart) and compare with earlier imaging.")
    if seen("nodule") and not ({"smoker", "weight_loss", "hemoptysis"} & present):
        notes.append("A possible nodule was flagged without risk factors in the history. Confirm on CT before acting on it.")
    return notes
