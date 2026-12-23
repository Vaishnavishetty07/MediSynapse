"""Retrieval-augmented evidence module.

Builds a short query for each finding, ranks the curated knowledge base with
BM25, and attaches the best matches. When live search is requested and the
machine is online, it also asks PubMed (NCBI E-utilities) for recent papers
and returns real PMIDs. Nothing is invented: every card links to its source.
"""
from __future__ import annotations

import json
import math
import re
import urllib.parse
import urllib.request
from collections import Counter

import numpy as np

from . import embeddings
from .kb import KB

STOP = set("a an and are as at be by for from has have in into is it its of on or that the this to with without was were will "
           "can may not no than then these those their there when which who whom over under about after before".split())


def _tok(text: str) -> list:
    return [w for w in re.findall(r"[a-z0-9\-]+", text.lower()) if w not in STOP and len(w) > 1]


class BM25:
    def __init__(self, docs: list, k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg = sum(self.len) / max(len(self.len), 1)
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def score(self, query: list, i: int) -> tuple:
        d, s, hits = self.docs[i], 0.0, []
        for t in set(query):
            f = d.get(t, 0)
            if not f:
                continue
            s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            hits.append(t)
        return s, hits


_INDEX = None


def _index():
    global _INDEX
    if _INDEX is None:
        docs = [_tok(" ".join([e["title"], e["summary"], e["keywords"], " ".join(e["tags"]) * 2])) for e in KB]
        _INDEX = BM25(docs)
    return _INDEX


def card(e: dict, relevance: float = 1.0, matched=None) -> dict:
    """Shape one knowledge-base entry as an evidence card. The link goes straight to the source."""
    return {
        "id": e["id"], "title": e["title"], "source": e["source"], "venue": e["venue"], "kind": e["kind"],
        "summary": e["summary"], "relevance": round(relevance, 2), "matched": sorted(set(matched or []))[:6],
        "url": e["url"], "links": e.get("links", []), "doi": e.get("doi"), "pmid": e.get("pmid"), "origin": "curated",
    }


def for_key(key: str, k: int = 3) -> list:
    """References for a finding key chosen by hand (edited or manually added findings)."""
    hits = [e for e in KB if key in e["tags"]]
    rank = {"guideline": 0, "primary": 1, "review": 2, "reference": 3}
    hits.sort(key=lambda e: rank.get(e["kind"], 9))
    return [card(e) for e in hits[:k]]


def build_query(finding: dict, symptom_labels: list) -> str:
    parts = [finding["label"], finding["key"], finding.get("location", ""), finding.get("severity", "")]
    parts += symptom_labels[:5]
    if finding["key"] in ("pneumonia", "consolidation"):
        parts += ["management", "follow-up"]
    if finding["key"] in ("effusion", "edema", "cardiomegaly"):
        parts += ["heart failure", "echocardiography"]
    if finding["key"] in ("nodule", "mass"):
        parts += ["CT follow-up", "smoking"]
    return " ".join(p for p in parts if p)


_KBVEC = {}


def _kb_vectors(enc):
    if enc.name not in _KBVEC:
        _KBVEC[enc.name] = enc.encode([f'{e["title"]}. {e["summary"]}' for e in KB])
    return _KBVEC[enc.name]


def retrieve(finding: dict, symptom_labels: list, k: int = 2) -> dict:
    q = build_query(finding, symptom_labels)
    qt = _tok(q)
    idx = _index()
    enc = embeddings.get_encoder()
    raw = [idx.score(qt, i) for i in range(len(KB))]
    bmax = max((r[0] for r in raw), default=0) or 1.0
    dense = None
    if enc is not None:
        try:
            dense = _kb_vectors(enc) @ enc.encode([q])[0]
        except Exception:
            dense = None
    scored = []
    for i, e in enumerate(KB):
        s, hits = raw[i]
        if dense is not None:
            s = 0.5 * (s / bmax) + 0.5 * max(0.0, float(dense[i]))
            s = s * 1.25 + 0.3 if finding["key"] in e["tags"] else s * 0.7
        elif finding["key"] in e["tags"]:
            s *= 1.8
            s += 1.0
        elif s > 0:
            s *= 0.55
        scored.append((s, i, hits))
    scored.sort(reverse=True)
    top = [t for t in scored if t[0] > 0][:k]
    best = top[0][0] if top else 1.0
    cards = [card(KB[i], min(1.0, sc / (best * 1.15)), hits) for sc, i, hits in top]
    return {"query": q, "cards": cards, "mode": "hybrid" if dense is not None else "keyword"}


def live_pubmed(query: str, n: int = 2, timeout: float = 6.0) -> list:
    """Ask PubMed for recent papers. Returns [] when offline or on any error."""
    try:
        base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        term = urllib.parse.quote(query + " AND (guideline[pt] OR review[pt] OR systematic review[pt])")
        with urllib.request.urlopen(f"{base}esearch.fcgi?db=pubmed&retmode=json&retmax={n}&sort=relevance&term={term}",
                                    timeout=timeout) as r:
            ids = json.load(r)["esearchresult"]["idlist"]
        if not ids:
            return []
        with urllib.request.urlopen(f"{base}esummary.fcgi?db=pubmed&retmode=json&id={','.join(ids)}", timeout=timeout) as r:
            data = json.load(r)["result"]
        out = []
        for pid in ids:
            d = data.get(pid, {})
            authors = d.get("authors", [])
            out.append({
                "id": f"pmid-{pid}", "title": d.get("title", "").rstrip("."),
                "source": (authors[0]["name"] + " et al." if authors else d.get("source", "PubMed")),
                "venue": f'{d.get("source", "")} {d.get("pubdate", "")}'.strip(),
                "kind": "live", "summary": "Live PubMed result. Open the record to read the abstract.",
                "relevance": 0.5, "matched": [], "url": f"https://pubmed.ncbi.nlm.nih.gov/{pid}/", "links": [], "doi": None, "pmid": pid, "origin": "pubmed",
            })
        return out
    except Exception:
        return []
