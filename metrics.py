"""Accuracy, precision, recall and F1 for MediSynapse findings. Same engine as the Metrics page in the web app.

Real data (needs radiologist or report-derived labels):
  python metrics.py --images path/to/images --labels labels.csv

  labels.csv columns: image, then one 0/1 column per finding, e.g.
      image,consolidation,effusion,cardiomegaly,edema,nodule,symptoms,age,sex
      img001.png,1,0,0,0,0,"fever and cough for 3 days",58,M
  ("pneumonia" is counted as consolidation. symptoms, age and sex are optional.)

Self-test on synthetic drawings (NOT real accuracy):
  python metrics.py --demo 200

Save heatmap overlays of example cases (correct and wrong ones) as PNG files:
  python metrics.py --demo 100 --heatmaps heatmaps

A finding counts as positive when the app marks it "present" (combined score 0.60 or more).
Add --include-possible to also count "possible" (0.35 or more).
"""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

from medisynapse import evaluation


def show(res: dict):
    print(f"\nCases: {res['cases']}   Exact-match accuracy (every label right): {100 * res['exact_match']:.1f}%\n")
    print(f"{'Finding':<16}{'Support':>8}{'Accuracy':>10}{'Precision':>11}{'Recall':>9}{'F1':>8}{'TP':>5}{'FP':>5}{'FN':>5}{'TN':>5}")
    for c, v in res["per_class"].items():
        print(f"{c:<16}{v['support']:>8}{v['accuracy']:>10.3f}{v['precision']:>11.3f}{v['recall']:>9.3f}{v['f1']:>8.3f}"
              f"{v['tp']:>5}{v['fp']:>5}{v['fn']:>5}{v['tn']:>5}")
    for k in ("macro", "micro"):
        v = res[k]
        print(f"{k + ' average':<16}{'':>8}{v['accuracy']:>10.3f}{v['precision']:>11.3f}{v['recall']:>9.3f}{v['f1']:>8.3f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--images", type=Path)
    ap.add_argument("--labels", type=Path)
    ap.add_argument("--demo", type=int, metavar="N", help="self-test on N synthetic drawings")
    ap.add_argument("--include-possible", action="store_true")
    ap.add_argument("--heatmaps", type=Path, metavar="DIR", help="save overlay PNGs of example cases here")
    ap.add_argument("--out", type=Path, default=Path("metrics_report.json"))
    a = ap.parse_args()
    if a.demo:
        cases, classes = evaluation.demo_cases(a.demo)
        print("SELF-TEST ON SYNTHETIC DRAWINGS. The demo engine was tuned on these, so this is not real accuracy.")
    elif a.images and a.labels:
        cases, classes, missing = evaluation.folder_cases(a.images, a.labels)
        if missing:
            print(f"Skipped {missing} labelled images that were not found.")
    else:
        ap.error("use --demo N, or --images DIR with --labels FILE.csv")
    res = evaluation.evaluate(cases, classes, a.include_possible, gallery=8 if a.heatmaps else 0)
    show(res)
    if a.heatmaps:
        a.heatmaps.mkdir(parents=True, exist_ok=True)
        for g in res["gallery"]:
            tag = "correct" if g["correct"] else "wrong"
            (a.heatmaps / f"{Path(g['name']).stem}_{tag}.jpg").write_bytes(base64.b64decode(g["overlay"].split(",", 1)[1]))
        print(f"\nSaved {len(res['gallery'])} heatmap overlays in {a.heatmaps}/")
    for g in res["gallery"]:
        g.pop("overlay", None)
    a.out.write_text(json.dumps(res, indent=2))
    print(f"Saved {a.out}")
