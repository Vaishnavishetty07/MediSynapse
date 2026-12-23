"""Build a small labelled test set from the Kaggle "Chest X-Ray Images (Pneumonia)" folders.

Expected layout (any of train/test/val works):
    chest_xray/test/NORMAL/*.jpeg
    chest_xray/test/PNEUMONIA/*.jpeg

Usage:
    python make_subset.py chest_xray/test --per-class 50
    python metrics.py --images subset --labels subset/labels.csv

Only the 'pneumonia' column is filled, because that dataset has no other labels.
"""
import argparse
import csv
import random
import shutil
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("folder", type=Path, help="folder holding NORMAL and PNEUMONIA")
ap.add_argument("--per-class", type=int, default=50)
ap.add_argument("--out", type=Path, default=Path("subset"))
ap.add_argument("--seed", type=int, default=1)
a = ap.parse_args()

rng = random.Random(a.seed)
a.out.mkdir(exist_ok=True)
rows = []
for cls, label in (("NORMAL", 0), ("PNEUMONIA", 1)):
    files = sorted(p for p in (a.folder / cls).glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not files:
        raise SystemExit(f"No images found in {a.folder / cls}")
    for p in rng.sample(files, min(a.per_class, len(files))):
        name = f"{cls.lower()}_{p.name}"
        shutil.copy(p, a.out / name)
        rows.append({"image": name, "pneumonia": label})
with open(a.out / "labels.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["image", "pneumonia"])
    w.writeheader()
    w.writerows(rows)
print(f"Wrote {len(rows)} images and {a.out / 'labels.csv'}")
