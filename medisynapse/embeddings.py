"""Shared biomedical sentence encoder.

Used twice: the history reader matches phrases in the symptom text to clinical
concepts, and the evidence search ranks guideline entries against each finding.
Loads a sentence-transformers model when the package is installed and the model
can be fetched. Returns None otherwise, and both callers fall back to rules.

Choose the model with MEDISYNAPSE_TEXT_MODEL. The default is a PubMedBERT-based
sentence encoder.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable

import numpy as np

DEFAULT_MODEL = "pritamdeka/S-PubMedBert-MS-MARCO"
_UNSET = object()
_ENC = _UNSET


@dataclass
class Encoder:
    name: str
    fn: Callable  # list[str] -> array (n, d), rows L2-normalised

    def encode(self, texts: list) -> np.ndarray:
        v = np.asarray(self.fn(list(texts)), dtype=np.float32)
        n = np.linalg.norm(v, axis=1, keepdims=True)
        return v / np.maximum(n, 1e-9)


def set_encoder(enc) -> None:
    """Install an encoder by hand (used by the tests)."""
    global _ENC
    _ENC = enc


def get_encoder():
    global _ENC
    if _ENC is not _UNSET:
        return _ENC
    try:
        from sentence_transformers import SentenceTransformer

        name = os.environ.get("MEDISYNAPSE_TEXT_MODEL", DEFAULT_MODEL)
        model = SentenceTransformer(name)
        _ENC = Encoder(name, lambda t: model.encode(t, normalize_embeddings=True, show_progress_bar=False))
    except Exception:
        _ENC = None
    return _ENC
