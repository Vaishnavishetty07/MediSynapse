"""Evaluation helpers from the project synopsis: BLEU, correct-sentence percentage and IoBB.

Usage with a JSONL file where each line is
  {"reference": "...", "generated": "...", "gt_box": [x0,y0,x1,y1], "pred_box": [x0,y0,x1,y1]}
  python evaluate.py results.jsonl

Boxes are normalised [x0, y0, x1, y1]. Run it on held-out MIMIC-CXR or IU-CXR
cases once a trained engine is plugged in; running it on the demo engine only
tests the bundled phantoms.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter


def _tok(s: str):
    return re.findall(r"[a-z0-9]+", s.lower())


def bleu(reference: str, generated: str, max_n: int = 4) -> float:
    """Sentence BLEU with add-one smoothing on n-gram precisions and a brevity penalty."""
    ref, hyp = _tok(reference), _tok(generated)
    if not hyp:
        return 0.0
    logs = []
    for n in range(1, max_n + 1):
        h = Counter(tuple(hyp[i:i + n]) for i in range(len(hyp) - n + 1))
        r = Counter(tuple(ref[i:i + n]) for i in range(len(ref) - n + 1))
        match = sum(min(c, r[g]) for g, c in h.items())
        total = max(sum(h.values()), 1)
        logs.append(math.log((match + 1) / (total + 1)))
    bp = 1.0 if len(hyp) > len(ref) else math.exp(1 - len(ref) / len(hyp))
    return bp * math.exp(sum(logs) / max_n)


def iobb(gt, pred) -> float:
    """Intersection over the ground-truth bounding box (not over the union)."""
    ix0, iy0 = max(gt[0], pred[0]), max(gt[1], pred[1])
    ix1, iy1 = min(gt[2], pred[2]), min(gt[3], pred[3])
    inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    area = max((gt[2] - gt[0]) * (gt[3] - gt[1]), 1e-9)
    return inter / area


def correct_sentence_pct(refs, hyps, key_terms) -> float:
    """Share of generated findings that name the same pathology and presence as the reference."""
    ok = 0
    for r, h in zip(refs, hyps):
        rt, ht = set(_tok(r)), set(_tok(h))
        if all((t in rt) == (t in ht) for t in key_terms):
            ok += 1
    return 100 * ok / max(len(refs), 1)


def main(path: str):
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    b = [bleu(r["reference"], r["generated"]) for r in rows]
    boxes = [iobb(r["gt_box"], r["pred_box"]) for r in rows if r.get("gt_box") and r.get("pred_box")]
    print(f"cases: {len(rows)}")
    print(f"BLEU-4 (mean): {sum(b) / len(b):.3f}")
    if boxes:
        print(f"IoBB (mean): {sum(boxes) / len(boxes):.3f}   hit rate at 0.5: {100 * sum(x >= .5 for x in boxes) / len(boxes):.1f}%")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
