"""Pneumonia-family differential, and the full list of class scores.

Why this exists
---------------
The public DenseNet-121 weights (and the Kaggle fine-tune) have no COVID-19 output. Every airspace opacity
therefore ends up as "pneumonia", including COVID-19 films. This module adds the missing step.

For any airspace finding (pneumonia, consolidation, lung opacity, infiltration) it splits the evidence between
three explanations, using where the opacity sits on the film and what the history says:

  * COVID-19: both lungs, outer edges, lower zones, patchy and hazy; loss of taste or smell, a positive test or
    contact, dry cough and body aches in the history.
  * Bacterial pneumonia: one lung, often a single lobe, dense and focal; productive cough, pleuritic pain.
  * Other viral pneumonia: both lungs, central or diffuse, rather than outer edges.

Two sources, and the result always says which one was used:

  * "model"   a trained multi-class DenseNet (train_multiclass.py) is installed. Its probabilities are used.
  * "pattern" no such model. Hand-set rules on the shape of the heatmap. These rules were tuned on the
              bundled synthetic drawings only. They are an explainable stand-in, not a validated classifier.
"""
from __future__ import annotations

import math

import numpy as np

from . import phantom as P

N = 256
AIRSPACE = ("pneumonia", "consolidation", "lung_opacity", "infiltration")
SUBTYPES = {"covid19": "COVID-19", "bacterial": "Bacterial pneumonia", "viral": "Viral pneumonia (non-COVID)"}

# history cues: id -> {subtype: log-odds shift when present}
HIST = {
    "anosmia": {"covid19": 1.8},
    "covid_contact": {"covid19": 2.2},
    "myalgia": {"covid19": 0.5, "viral": 0.4},
    "dry_cough": {"covid19": 0.5, "viral": 0.4, "bacterial": -0.4},
    "sore_throat": {"covid19": 0.3, "viral": 0.4},
    "fever": {"bacterial": 0.3, "covid19": 0.2, "viral": 0.2},
    "productive_cough": {"bacterial": 1.0, "covid19": -0.3},
    "pleuritic": {"bacterial": 0.7},
    "dyspnea": {"covid19": 0.2},
}
# the same cue reported as ABSENT
HIST_ABSENT = {
    "covid_contact": {"covid19": -0.5},
    "anosmia": {"covid19": -0.3},
    "productive_cough": {"bacterial": -0.4},
}

GROUPS = {
    "Infection": ("covid19", "bacterial", "viral", "pneumonia", "consolidation", "infiltration", "lung_opacity"),
    "Heart and fluid": ("cardiomegaly", "edema", "effusion", "enlarged_cardiomediastinum", "pleural_thickening"),
    "Lung structure": ("atelectasis", "emphysema", "fibrosis", "nodule", "mass", "lung_lesion", "pneumothorax"),
    "Other": ("hernia", "fracture", "normal"),
}
GROUP_OF = {k: g for g, ks in GROUPS.items() for k in ks}


def _masks():
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / (N - 1)

    def ell(cx, cy, rx, ry):
        return (((xx - cx) / (rx * 0.88)) ** 2 + ((yy - cy) / (ry * 0.88)) ** 2) <= 1

    medial = np.abs(xx - 0.5) > 0.075
    R = ell(*P.RIGHT_LUNG) & medial & (xx < 0.5)
    L = ell(*P.LEFT_LUNG) & medial & (xx >= 0.5)
    outer = (np.abs(xx - 0.5) > 0.24)
    return xx, yy, R, L, outer


_XX, _YY, _R, _L, _OUTER = _masks()


def geometry(heat) -> dict | None:
    """Describe where a heatmap sits. All values are shares between 0 and 1."""
    from scipy import ndimage as ndi

    h = np.clip(np.asarray(heat, dtype=np.float32), 0, 1)
    if h.shape != (N, N):
        return None
    lungs = _R | _L
    h = h * lungs
    tot = float(h.sum())
    if tot < 1e-3:
        return None
    mr, ml = float((h * _R).sum()), float((h * _L).sum())
    bilateral = min(mr, ml) / max(mr, ml, 1e-6)
    peripheral = float(h[_OUTER].sum() / tot)
    lower = float(h[_YY > 0.50].sum() / tot)
    hot = (h > 0.4)
    lab, n = ndi.label(hot)
    sizes = ndi.sum(hot, lab, range(1, n + 1)) if n else []
    focal = float(max(sizes) / max(hot.sum(), 1)) if n else 0.0
    coverage = float(hot.sum() / lungs.sum())
    return {"bilateral": round(bilateral, 3), "peripheral": round(peripheral, 3), "lower": round(lower, 3),
            "focal": round(focal, 3), "regions": int(n), "coverage": round(coverage, 3)}


def _softmax(z: dict) -> dict:
    m = max(z.values())
    e = {k: math.exp(v - m) for k, v in z.items()}
    s = sum(e.values())
    return {k: v / s for k, v in e.items()}


def _pattern_logits(g: dict) -> tuple:
    """Pattern rules. Each term is a plain-language reason that can be shown to the clinician."""
    bil, per, low, foc, cov = g["bilateral"], g["peripheral"], g["lower"], g["focal"], g["coverage"]
    z = {"covid19": -1.0, "bacterial": -0.4, "viral": -1.0}
    why = []
    z["covid19"] += 3.0 * bil + 2.4 * (per - 0.6) + 1.2 * (low - 0.5)
    z["bacterial"] += 3.2 * (1 - bil) + 1.0 * (foc - 0.5)
    z["viral"] += 2.2 * bil - 3.0 * (per - 0.6) + 1.5 * cov
    if bil >= 0.5:
        why.append(("Opacity in both lungs", "covid19"))
        if per >= 0.7:
            why.append(("Opacity sits at the outer edges of the lungs", "covid19"))
        elif per <= 0.45:
            why.append(("Opacity is central rather than at the lung edges", "viral"))
        if low >= 0.55:
            why.append(("Lower zones are most affected", "covid19"))
        if g["regions"] >= 3:
            why.append(("Several separate patches", "covid19"))
    elif bil <= 0.2:
        why.append(("Opacity in one lung only", "bacterial"))
        if foc >= 0.8:
            why.append(("One solid, focal area", "bacterial"))
    return z, why


def _history_logits(sym) -> tuple:
    z = {k: 0.0 for k in SUBTYPES}
    why = []
    for s in getattr(sym, "signals", []):
        table = HIST.get(s.id) if s.present else HIST_ABSENT.get(s.id)
        if not table:
            continue
        for k, v in table.items():
            z[k] += v
        top = max(table, key=lambda k: abs(table[k]))
        why.append((f"{s.label}" if s.present else f"No {s.label.lower()}", top if table[top] > 0 else _opposite(top)))
    if getattr(sym, "age", None) and sym.age >= 65:
        z["bacterial"] += 0.3
    return z, why


def _opposite(k):
    return "bacterial" if k == "covid19" else "covid19"


def subtype(vout: dict, scores: dict, sym, mc: dict | None = None) -> dict | None:
    """Split airspace evidence between COVID-19, bacterial and other viral pneumonia. None when there is no airspace evidence."""
    airspace = max((scores.get(k, {}).get("score", 0.0) for k in AIRSPACE), default=0.0)
    if airspace < 0.2 and not mc:
        return None
    hz, hwhy = _history_logits(sym)
    reasons = []
    if mc:
        z = {k: math.log(max(mc.get(k, 0.0), 1e-4)) for k in SUBTYPES if k in mc}
        if not z:
            return None
        for k in SUBTYPES:
            z.setdefault(k, math.log(1e-4))
        source, geo = "model", None
        airspace = max(airspace, 1 - mc.get("normal", 1.0))
        reasons.append({"text": "Trained multi-class model output", "favours": max(z, key=z.get)})
    else:
        best = max((k for k in AIRSPACE if k in vout and vout[k].get("heat") is not None),
                   key=lambda k: vout[k]["p"], default=None)
        geo = geometry(vout[best]["heat"]) if best else None
        if geo is None:
            return None
        z, pwhy = _pattern_logits(geo)
        source = "pattern"
        reasons += [{"text": t, "favours": f} for t, f in pwhy]
    temp = 1.2 if mc else 2.0  # soften: pattern rules should never read as certainty
    z = {k: (z[k] + (0.6 if mc else 1.0) * hz[k]) / temp for k in SUBTYPES}
    reasons += [{"text": t, "favours": f} for t, f in hwhy]
    share = _softmax(z)
    top = max(share, key=share.get)
    return {
        "source": source,
        "airspace": round(airspace, 3),
        "top": top, "top_label": SUBTYPES[top],
        "probs": [{"key": k, "label": SUBTYPES[k], "share": round(share[k], 3), "score": round(airspace * share[k], 3)}
                  for k in sorted(share, key=share.get, reverse=True)],
        "reasons": reasons[:8],
        "features": geo,
    }


def class_scores(vout: dict, scores: dict, sub: dict | None, mc: dict | None, labels: dict) -> list:
    """One row for every class the system knows, assessed or not, so nothing is hidden behind the top prediction."""
    rows = []
    assessed = {k for k in labels if k in vout}
    for key, label in labels.items():
        s = scores.get(key)
        rows.append({"key": key, "label": label, "assessed": key in assessed,
                     "score": round(s["score"], 3) if s else (0.0 if key in assessed else None),
                     "image_score": round(s["image_score"], 3) if s else None,
                     "group": GROUP_OF.get(key, "Other"), "source": "image model"})
    if sub:
        for sp in sub["probs"]:
            rows.append({"key": sp["key"], "label": sp["label"], "assessed": True, "score": sp["score"], "image_score": None,
                         "group": "Infection", "source": "trained model" if sub["source"] == "model" else "pattern estimate"})
    abnormal = [r["score"] for r in rows if r["assessed"] and r["score"] is not None and r["key"] in labels
                and r["key"] not in ("lung_opacity", "infiltration", "enlarged_cardiomediastinum", "pleural_thickening")]
    if mc and "normal" in mc:
        normal = mc["normal"]
    else:
        normal = 1 - max(abnormal, default=0.0)
    rows.append({"key": "normal", "label": "No significant finding", "assessed": True, "score": round(max(0.0, normal), 3),
                 "image_score": None, "group": "Other", "source": "trained model" if mc and "normal" in mc else "derived"})
    for r in rows:
        r["state"] = ("present" if (r["score"] or 0) >= 0.60 else "possible" if (r["score"] or 0) >= 0.35 else "low") if r["assessed"] and r["key"] != "normal" else ("n/a" if not r["assessed"] else "info")
    rows.sort(key=lambda r: (not r["assessed"], -(r["score"] or 0)))
    return rows
