"""End-to-end orchestration with per-stage timings."""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from . import clinical_nlp, differential, fusion, models, rag, report, symptoms, vision


def run(raw: bytes, filename: str, text: str, age, sex, live: bool = False, fast: bool = False) -> dict:
    """fast=True skips evidence, heatmap images and the display image. Used by the metrics runs."""
    timings = {}
    t = time.perf_counter()
    gray, vout, engine, _ = vision.analyse(raw, filename)
    timings["image"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    sym = symptoms.parse(text, age, sex, reader=clinical_nlp.get_reader())
    timings["symptoms"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    fused = fusion.fuse(vout, sym)
    mc = vout.pop("_multiclass", None)
    sub = differential.subtype(vout, fused["scores"], sym, mc)
    class_rows = differential.class_scores(vout, fused["scores"], sub, mc, vision.LABELS)
    for f in fused["findings"]:
        if sub and f["key"] in differential.AIRSPACE and f["state"] != "not seen":
            f["subtype"] = sub
    timings["fusion"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    labels = [s.label for s in sym.signals if s.present]
    evidence = {}
    for f in fused["findings"]:
        if f["state"] == "not seen" or fast:
            continue
        e = rag.retrieve(f, labels)
        if f.get("subtype") and f["subtype"]["probs"][0]["share"] >= 0.30:
            # the opacity could be COVID-19: add the evidence for that explanation first
            top = f["subtype"]["top"]
            extra = rag.retrieve({"key": top, "label": f["subtype"]["top_label"], "location": f["location"], "severity": f["severity"]}, labels, k=2)
            have = {c["id"] for c in e["cards"]}
            e["cards"] = [c for c in extra["cards"] if c["id"] not in have][:2] + e["cards"]
        if live:
            e["cards"] += rag.live_pubmed(e["query"])
        evidence[f["key"]] = e
    timings["retrieval"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    rep = report.build(fused["findings"], sym, evidence, fused["discordance"], engine)
    findings = []
    for i, f in enumerate(fused["findings"]):
        heat = f.pop("_heat", None)
        f["id"] = f"f{i + 1}"
        f["heatmap"] = vision.heat_to_gray(heat) if (not fast) and heat is not None and f["state"] != "not seen" and sum(f["bbox"]) else None
        f["sentence"] = report.sentence(f)
        findings.append(f)
    display = None if fast else vision.to_data_uri(
        (vision.square_resize(vision.load_gray(raw, filename), 1024) * 255).astype("uint8"), "L", "PNG")
    timings["report"] = (time.perf_counter() - t) * 1000

    return {
        "id": uuid.uuid4().hex[:10],
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "models": models.status(),
        "engine": {"name": engine.name, "kind": engine.kind, "description": engine.description},
        "image": display,
        "patient": {"age": sym.age, "sex": sym.sex, "text": text},
        "signals": [s.__dict__ for s in sym.signals],
        "findings": findings,
        "class_scores": class_rows,
        "subtype": sub,
        "evidence": evidence,
        "report": rep,
        "timings": {k: round(v, 1) for k, v in timings.items()},
    }
