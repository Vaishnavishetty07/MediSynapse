"""Which model powers each step. Drives the header badge and the report."""
from __future__ import annotations

from . import embeddings, vision


def status() -> dict:
    eng = vision.get_engine()
    enc = embeddings.get_encoder()
    mc = vision.get_multiclass()
    comps = [
        {"id": "film", "name": "Film reader", "mode": "model" if eng.kind == "densenet" else "rules",
         "model": eng.name, "note": eng.description},
        {"id": "history", "name": "History reader", "mode": "model" if enc else "rules",
         "model": f"{enc.name} plus rules" if enc else "Rule-based symptom parser",
         "note": "A biomedical language model finds paraphrased symptoms; rules handle negation and duration."
                 if enc else "Rules and a symptom dictionary. Install the model extras to add a language model."},
        {"id": "evidence", "name": "Evidence search", "mode": "model" if enc else "rules",
         "model": f"BM25 plus {enc.name}" if enc else "BM25 keyword ranking",
         "note": "Hybrid keyword and embedding ranking over the curated evidence set."
                 if enc else "Keyword ranking only. Install the model extras for embedding search."},
        {"id": "diagnosis", "name": "COVID-19 vs pneumonia", "mode": "model" if mc else "rules",
         "model": mc.name if mc else "Pattern rules on the heatmap plus history cues",
         "note": "A trained multi-class model separates COVID-19, viral and bacterial pneumonia."
                 if mc else "No trained COVID-19 model is installed, so the split between COVID-19 and other pneumonia is a pattern-based estimate. See train_multiclass.py."},
    ]
    return {"components": comps, "trained": sum(c["mode"] == "model" for c in comps), "total": len(comps)}
