"""Accuracy, precision, recall and F1 for the findings, plus heatmap overlays from the same run."""
from __future__ import annotations

import base64
import csv
import io
import random
from pathlib import Path

from PIL import Image

from . import phantom, pipeline

ALIAS = {"pneumonia": "consolidation"}  # the app names a consolidation "pneumonia" when the history supports it
META = {"image", "symptoms", "age", "sex"}
DEMO_CLASSES = ["consolidation", "effusion", "cardiomegaly", "edema", "nodule"]


# ------------------------------------------------------------------ cases
def demo_cases(n: int, seed: int = 1) -> tuple:
    import numpy as np

    rng = random.Random(seed)
    cases = []
    for i in range(n):
        truth = tuple(c for c in DEMO_CLASSES if rng.random() < 0.3)
        arr = phantom.build(truth, seed=1000 + i)
        buf = io.BytesIO()
        Image.fromarray((arr * 255).astype(np.uint8), "L").save(buf, "PNG")
        cases.append(dict(name=f"drawing_{i:03d}.png", raw=buf.getvalue(), truth=set(truth), text="", age=None, sex=None))
    return cases, DEMO_CLASSES


def folder_cases(images: Path, labels: Path, limit: int | None = None) -> tuple:
    with open(labels, newline="", encoding="utf-8") as fh:
        table = list(csv.DictReader(fh))
    if not table:
        raise ValueError("labels.csv is empty.")
    classes = [c for c in table[0].keys() if c not in META]
    if not classes:
        raise ValueError("labels.csv needs at least one finding column besides image.")
    cases, missing = [], 0
    for r in table[:limit] if limit else table:
        p = images / r["image"]
        if not p.exists():
            missing += 1
            continue
        truth = {ALIAS.get(c, c) for c in classes if str(r[c]).strip().lower() in ("1", "1.0", "true")}
        age = int(r["age"]) if (r.get("age") or "").strip().isdigit() else None
        cases.append(dict(name=r["image"], raw=p.read_bytes(), truth=truth, text=r.get("symptoms") or "",
                          age=age, sex=(r.get("sex") or None)))
    if not cases:
        raise ValueError(f"None of the images listed in labels.csv were found in {images}.")
    return cases, sorted({ALIAS.get(c, c) for c in classes}), missing


# ------------------------------------------------------------------ scoring
def predicted(res: dict, include_possible: bool) -> set:
    ok = {"present", "possible"} if include_possible else {"present"}
    return {ALIAS.get(f["key"], f["key"]) for f in res["findings"] if f["state"] in ok}


def score(rows: list, classes: list) -> dict:
    n = len(rows)
    out, tp_s, fp_s, fn_s, tn_s = {}, 0, 0, 0, 0
    for c in classes:
        tp = sum(1 for t, p in rows if c in t and c in p)
        fp = sum(1 for t, p in rows if c not in t and c in p)
        fn = sum(1 for t, p in rows if c in t and c not in p)
        tn = n - tp - fp - fn
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        out[c] = dict(tp=tp, fp=fp, fn=fn, tn=tn, support=tp + fn, accuracy=(tp + tn) / n,
                      precision=prec, recall=rec, f1=f1)
        tp_s += tp; fp_s += fp; fn_s += fn; tn_s += tn
    exact = sum(int({x for x in t if x in classes} == {x for x in p if x in classes}) for t, p in rows) / n
    macro = {k: sum(v[k] for v in out.values()) / len(out) for k in ("accuracy", "precision", "recall", "f1")}
    mp = tp_s / (tp_s + fp_s) if tp_s + fp_s else 0.0
    mr = tp_s / (tp_s + fn_s) if tp_s + fn_s else 0.0
    micro = dict(accuracy=(tp_s + tn_s) / (n * len(classes)), precision=mp, recall=mr,
                 f1=2 * mp * mr / (mp + mr) if mp + mr else 0.0)
    return dict(per_class=out, macro=macro, micro=micro, exact_match=exact, cases=n, classes=classes)


# ------------------------------------------------------------------ heatmap overlays
def _decode(uri: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))


def overlay(res: dict, size: int = 320) -> str:
    """The film with the heatmaps of every present finding laid over it, as a JPEG data URI."""
    base = _decode(res["image"]).convert("RGBA").resize((size, size), Image.LANCZOS)
    for f in res["findings"]:
        if f["state"] == "present" and f.get("heatmap"):
            heat = _decode(f["heatmap"]).convert("RGBA").resize((size, size), Image.BICUBIC)
            base = Image.alpha_composite(base, heat)
    buf = io.BytesIO()
    base.convert("RGB").save(buf, "JPEG", quality=84)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def evaluate(cases: list, classes: list, include_possible: bool = False, gallery: int = 6) -> dict:
    rows, records = [], []
    for c in cases:
        res = pipeline.run(c["raw"], c["name"], c["text"], c["age"], c["sex"], fast=True)
        pred = predicted(res, include_possible)
        rows.append((c["truth"], pred))
        records.append(dict(case=c, pred=pred))
    out = score(rows, classes)

    def wrong(r):
        t = {x for x in r["case"]["truth"] if x in classes}
        return t != {x for x in r["pred"] if x in classes}
    errors = [r for r in records if wrong(r)][: gallery // 2]
    good = [r for r in records if not wrong(r) and r["case"]["truth"]][: gallery - len(errors)]
    chosen = errors + good
    if len(chosen) < gallery:
        chosen += [r for r in records if r not in chosen][: gallery - len(chosen)]
    out["gallery"] = []
    for r in chosen:
        c = r["case"]
        res = pipeline.run(c["raw"], c["name"], c["text"], c["age"], c["sex"])
        t = sorted(x for x in c["truth"] if x in classes)
        p = sorted(x for x in r["pred"] if x in classes)
        out["gallery"].append(dict(name=c["name"], truth=t, predicted=p, correct=(t == p), overlay=overlay(res)))
    return out
