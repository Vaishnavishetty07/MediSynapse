"""Import the Indiana University chest X-ray collection from Hugging Face into MediSynapse.

    pip install datasets
    huggingface-cli login                 # the dataset may require a logged-in account
    python import_iu_cxr.py --inspect     # print the columns first
    python import_iu_cxr.py --limit 100   # save 100 random images plus labels.csv in ./iu_cxr
    python metrics.py --images iu_cxr --labels iu_cxr/labels.csv

What it does
  * saves each image as a grayscale PNG
  * builds labels.csv with one 0/1 column per finding, read from the report text
  * copies the "indication" text (the reason for the exam) into a `symptoms` column when the dataset has one,
    so metrics.py runs the full film-plus-history pipeline

IMPORTANT: the labels are WEAK. They come from keyword matching with negation on the radiology report,
not from a radiologist reading the image. "No pleural effusion" counts as absent, but unusual phrasing
will be missed. Report accuracy against these labels as agreement with report-derived labels.
The column names were not checked against the real dataset (no internet where this was written).
Run --inspect and pass --image-col / --text-cols if the detection guesses wrong.
"""
from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

DATASET = "MLforHealthcare/Indiana_University_Chest_X-ray_Collection"

TERMS = {
    "consolidation": r"consolidat|pneumonia|air-?space (?:disease|opacit)|lobar opacit|infiltrat",
    "effusion": r"effusion",
    "cardiomegaly": r"cardiomegaly|enlarged heart|heart (?:size )?(?:is )?(?:mildly |moderately |markedly )?enlarged|"
                    r"cardiac silhouette (?:is )?(?:mildly |moderately |markedly )?enlarged|enlarged cardiac silhouette",
    "edema": r"edema|oedema|pulmonary (?:vascular )?congestion|vascular congestion",
    "nodule": r"nodul",
    "pneumothorax": r"pneumothora",
    "mass": r"\bmass\b|\bmasses\b",
}
NEG = re.compile(r"\b(no|without|negative for|free of|absence of|absent|resolved|not|nor)\b", re.I)
BREAK = re.compile(r"\b(but|however|although|except)\b", re.I)


def weak_labels(text: str) -> dict:
    """0/1 per finding from report text. A mention counts only if it is not negated."""
    out = {k: 0 for k in TERMS}
    for sent in re.split(r"[.;\n]", text or ""):
        for key, pat in TERMS.items():
            for m in re.finditer(pat, sent, re.I):
                before = sent[:m.start()]
                before = BREAK.split(before)[-1]  # a "but" or "however" ends the negation
                window = " ".join(before.split()[-10:])
                after = sent[m.end():m.end() + 30]
                negated = bool(NEG.search(window)) or bool(re.match(r"\W*(?:is|are|was|were)?\s*(?:not|absent|excluded)\b", after, re.I))
                if not negated:
                    out[key] = 1
    return out


def convert(rows, image_col: str, text_cols: list, indication_col: str | None, out: Path, limit: int | None = None):
    """rows: iterable of dicts. Returns the number of images written."""
    out.mkdir(parents=True, exist_ok=True)
    table, n = [], 0
    for i, row in enumerate(rows):
        if limit is not None and n >= limit:
            break
        img = row.get(image_col)
        if img is None or not hasattr(img, "convert"):
            continue
        report = " ".join(str(row[c]) for c in text_cols if row.get(c))
        name = f"iu_{i:06d}.png"
        img.convert("L").save(out / name)
        rec = {"image": name, **weak_labels(report)}
        if indication_col and row.get(indication_col):
            rec["symptoms"] = str(row[indication_col]).strip()
        table.append(rec)
        n += 1
    cols = ["image", *TERMS.keys()] + (["symptoms"] if any("symptoms" in r for r in table) else [])
    with open(out / "labels.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in table:
            w.writerow(r)
    return n, table


def detect(features: dict, columns: list):
    from datasets import Image as HFImage

    image_col = next((k for k, f in features.items() if isinstance(f, HFImage)), None)
    if image_col is None:
        image_col = next((c for c in columns if c.lower() in ("image", "img", "xray", "x-ray", "images")), None)
    low = {c: c.lower() for c in columns}
    text_cols = [c for c, l in low.items() if any(w in l for w in ("impression", "finding", "report", "caption", "text"))
                 and "indication" not in l]
    ind = next((c for c, l in low.items() if "indication" in l or "history" in l), None)
    return image_col, text_cols, ind


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default=DATASET)
    ap.add_argument("--split", default=None)
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--out", type=Path, default=Path("iu_cxr"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--inspect", action="store_true", help="print the columns and one example, then stop")
    ap.add_argument("--image-col")
    ap.add_argument("--text-cols", nargs="*")
    ap.add_argument("--indication-col")
    a = ap.parse_args()

    try:
        from datasets import load_dataset
    except ImportError:
        raise SystemExit("Install the library first:  pip install datasets")
    ds = load_dataset(a.name)
    split = a.split or ("train" if "train" in ds else next(iter(ds)))
    d = ds[split]
    print(f"Split '{split}': {len(d)} rows. Columns: {d.column_names}")
    img_col, txt_cols, ind = detect(d.features, d.column_names)
    img_col = a.image_col or img_col
    txt_cols = a.text_cols if a.text_cols is not None else txt_cols
    ind = a.indication_col or ind
    print(f"Image column: {img_col}   Report columns: {txt_cols}   Indication column: {ind}")
    if a.inspect:
        ex = d[0]
        for k, v in ex.items():
            print(f"  {k}: {str(v)[:120]!r}")
        return
    if not img_col or not txt_cols:
        raise SystemExit("Could not find the image or report columns. Run --inspect, then pass --image-col and --text-cols.")
    d = d.shuffle(seed=a.seed)
    n, table = convert(d, img_col, txt_cols, ind, a.out, a.limit)
    pos = {k: sum(r[k] for r in table) for k in TERMS}
    print(f"Saved {n} images and {a.out / 'labels.csv'}")
    print("Positive labels:", pos)
    print(f"Next:  python metrics.py --images {a.out} --labels {a.out / 'labels.csv'}")


if __name__ == "__main__":
    main()
