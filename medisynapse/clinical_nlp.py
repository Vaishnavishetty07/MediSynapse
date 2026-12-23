"""Language-model layer of the history reader.

The rule-based parser in symptoms.py catches the phrasing it knows. This layer
embeds each clause of the history with the biomedical encoder and compares it
with short descriptions of each clinical concept, so paraphrases such as
"struggling to catch my breath" or "bringing up bloody phlegm" are still found.
Negation is checked with the same rules as before, so "denies struggling to
breathe" does not count.

The similarity threshold depends on the encoder. Calibrate it on real notes.
"""
from __future__ import annotations

import os
import re

import numpy as np

from . import embeddings

CONCEPTS = {
    "fever": "the patient has a fever, high temperature, chills or rigors",
    "cough": "the patient has a cough",
    "productive_cough": "coughing up phlegm or sputum",
    "dyspnea": "the patient is short of breath or struggling to breathe",
    "orthopnea": "cannot lie flat and needs extra pillows to breathe at night",
    "pnd": "wakes at night gasping for air",
    "leg_swelling": "swollen ankles or legs",
    "chest_pain": "pain or tightness in the chest",
    "pleuritic": "sharp chest pain when breathing in",
    "hemoptysis": "coughing up blood or blood-streaked sputum",
    "weight_loss": "unintentional weight loss",
    "night_sweats": "drenching night sweats",
    "smoker": "history of smoking cigarettes",
    "wheeze": "wheezing or whistling when breathing",
    "trauma": "recent injury to the chest or ribs",
    "sudden_onset": "symptoms that started suddenly",
    "hypertension": "history of high blood pressure",
    "cardiac_hx": "history of heart failure or heart disease",
}
SPLIT = re.compile(r"[.;\n]|,|\band\b|\bwith\b|\bbut\b|\balso\b", re.I)


class SemanticReader:
    def __init__(self, encoder=None, threshold: float | None = None):
        self.enc = encoder or embeddings.get_encoder()
        self.threshold = threshold if threshold is not None else float(os.environ.get("MEDISYNAPSE_TEXT_THRESHOLD", "0.62"))
        self.ids = list(CONCEPTS)
        self._cvec = self.enc.encode([CONCEPTS[i] for i in self.ids]) if self.enc else None

    @property
    def available(self) -> bool:
        return self.enc is not None

    def extra(self, text: str, already: set) -> list:
        """Signals the rules missed. `already` holds concept ids the rules found."""
        from .symptoms import LEXICON, Signal

        if not self.available:
            return []
        clauses = []
        pos = 0
        for m in list(SPLIT.finditer(text)) + [None]:
            end = m.start() if m else len(text)
            seg = text[pos:end]
            if len(re.findall(r"[A-Za-z]+", seg)) >= 2:
                clauses.append((pos, end, seg.strip()))
            pos = m.end() if m else len(text)
        if not clauses:
            return []
        sims = self.enc.encode([c[2] for c in clauses]) @ self._cvec.T
        out, used = [], set(already)
        for (start, end, seg), row in zip(clauses, sims):
            j = int(np.argmax(row))
            cid, s = self.ids[j], float(row[j])
            if s < self.threshold or cid in used:
                continue
            # negation inside the clause itself: "denies struggling to breathe", "no wheeze"
            neg = bool(re.search(r"\b(no|not|denies|denied|without|never|negative for|free of)\b", " ".join(seg.split()[:5]), re.I))
            out.append(Signal(cid, LEXICON[cid][0], not neg, "…" + seg[:60] + "…", None, None, None, "model", round(s, 3)))
            used.add(cid)
        return out


_READER = None


def get_reader():
    global _READER
    if _READER is None or _READER.enc is not embeddings.get_encoder():
        _READER = SemanticReader()
    return _READER
