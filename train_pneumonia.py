"""Fine-tune DenseNet-121 on the Kaggle "Chest X-Ray Images (Pneumonia)" dataset.

    pip install -r requirements-models.txt
    python train_pneumonia.py path/to/chest_xray                 # full run
    python train_pneumonia.py path/to/chest_xray --limit 100     # quick check: 100 images per class, 1 epoch

Writes models/pneumonia_densenet121.pt and models/pneumonia_training_report.json.
The app uses these weights automatically the next time it starts.

How it avoids the usual mistakes
  * The dataset's own val folder has only 16 images, so a validation set is cut from train instead.
  * The cut is by patient (parsed from the file name), so one child's films never sit on both sides.
  * The test folder is touched once, at the end.
  * Classes are imbalanced (about three pneumonia films for each normal one), so the loss is class-weighted.
  * No horizontal flips: the heart sits on one side, and a flipped film is anatomically wrong.

This dataset is pediatric (ages 1 to 5) and labels only NORMAL or PNEUMONIA. A model trained on it
will not transfer reliably to adult films, and it can only ever report pneumonia.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import time
from pathlib import Path

EXT = {".jpg", ".jpeg", ".png"}
CLASSES = ["NORMAL", "PNEUMONIA"]


# ---------------------------------------------------------------- data helpers (no torch needed)
def find_root(p: Path) -> Path:
    """The Kaggle zip often nests the folder twice. Find the directory that holds train and test."""
    for cand in [p, *sorted(x for x in p.rglob("*") if x.is_dir() and "__MACOSX" not in x.parts)]:
        if (cand / "train").is_dir() and (cand / "test").is_dir():
            return cand
    raise SystemExit(f"Could not find train and test folders under {p}")


def list_split(root: Path, split: str) -> list:
    items = []
    for label, cls in enumerate(CLASSES):
        for f in sorted((root / split / cls).glob("*")):
            if f.suffix.lower() in EXT:
                items.append((f, label))
    return items


def group_id(path: Path) -> str:
    """Patient key from the file name: person123_bacteria_456.jpeg, IM-0115-0001.jpeg, NORMAL2-IM-1427-0001.jpeg."""
    n = path.name
    m = re.search(r"person(\d+)", n, re.I)
    if m:
        return "p" + m.group(1)
    m = re.search(r"IM-(\d+)", n, re.I)
    if m:
        return "n" + m.group(1)
    return path.stem


def split_by_group(items: list, val_frac: float, seed: int) -> tuple:
    groups = sorted({group_id(p) for p, _ in items})
    random.Random(seed).shuffle(groups)
    val_groups = set(groups[: max(1, int(len(groups) * val_frac))])
    train = [it for it in items if group_id(it[0]) not in val_groups]
    val = [it for it in items if group_id(it[0]) in val_groups]
    return train, val


def subsample(items: list, per_class: int, seed: int) -> list:
    rng = random.Random(seed)
    out = []
    for label in (0, 1):
        pool = [it for it in items if it[1] == label]
        out += rng.sample(pool, min(per_class, len(pool)))
    return out


# ---------------------------------------------------------------- metrics (no sklearn needed)
def auc_roc(y: list, s: list) -> float:
    pos = [a for a, b in zip(s, y) if b == 1]
    neg = [a for a, b in zip(s, y) if b == 0]
    if not pos or not neg:
        return float("nan")
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def binary_metrics(y: list, probs: list, thr: float = 0.5) -> dict:
    pred = [int(p >= thr) for p in probs]
    tp = sum(1 for a, b in zip(y, pred) if a == 1 and b == 1)
    fp = sum(1 for a, b in zip(y, pred) if a == 0 and b == 1)
    fn = sum(1 for a, b in zip(y, pred) if a == 1 and b == 0)
    tn = sum(1 for a, b in zip(y, pred) if a == 0 and b == 0)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return dict(accuracy=(tp + tn) / max(len(y), 1), precision=prec, recall=rec,
                f1=2 * prec * rec / (prec + rec) if prec + rec else 0.0,
                auc=auc_roc(y, probs), tp=tp, fp=fp, fn=fn, tn=tn, threshold=thr)


def best_threshold(y: list, probs: list) -> float:
    cands = sorted(set(round(p, 3) for p in probs)) or [0.5]
    return max(cands, key=lambda t: binary_metrics(y, probs, t)["f1"])


# ---------------------------------------------------------------- training
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path, help="the unzipped chest_xray folder")
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--size", type=int, default=224)
    ap.add_argument("--val-frac", type=float, default=0.15)
    ap.add_argument("--limit", type=int, default=0, help="images per class for a quick check (also sets epochs to 1)")
    ap.add_argument("--no-pretrained", action="store_true", help="skip the ImageNet starting weights (no download)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path, default=Path("models"))
    a = ap.parse_args()

    import torch
    import torch.nn as nn
    import torchvision
    from PIL import Image
    from torch.utils.data import DataLoader, Dataset
    from torchvision import transforms as T

    torch.manual_seed(a.seed)
    random.seed(a.seed)
    device = ("cuda" if torch.cuda.is_available()
              else "mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
    print(f"Device: {device}")

    root = find_root(a.folder)
    train_all, test_items = list_split(root, "train"), list_split(root, "test")
    if a.limit:
        train_all, test_items = subsample(train_all, a.limit * 2, a.seed), subsample(test_items, a.limit, a.seed)
        a.epochs = 1
    train_items, val_items = split_by_group(train_all, a.val_frac, a.seed)
    count = lambda it: (sum(1 for _, l in it if l == 0), sum(1 for _, l in it if l == 1))
    print(f"Train {len(train_items)} {count(train_items)}  Val {len(val_items)} {count(val_items)}  "
          f"Test {len(test_items)} {count(test_items)}   (NORMAL, PNEUMONIA)")

    norm = T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    tf_train = T.Compose([T.Resize((a.size + 32, a.size + 32)), T.RandomResizedCrop(a.size, scale=(0.8, 1.0)),
                          T.RandomRotation(8), T.ColorJitter(0.2, 0.2), T.ToTensor(), norm])
    tf_eval = T.Compose([T.Resize((a.size, a.size)), T.ToTensor(), norm])

    class DS(Dataset):
        def __init__(self, items, tf):
            self.items, self.tf = items, tf

        def __len__(self):
            return len(self.items)

        def __getitem__(self, i):
            p, y = self.items[i]
            return self.tf(Image.open(p).convert("RGB")), y

    mk = lambda it, tf, shuffle: DataLoader(DS(it, tf), batch_size=a.batch, shuffle=shuffle, num_workers=0)
    dl_train, dl_val, dl_test = mk(train_items, tf_train, True), mk(val_items, tf_eval, False), mk(test_items, tf_eval, False)

    weights = None if a.no_pretrained else torchvision.models.DenseNet121_Weights.DEFAULT
    model = torchvision.models.densenet121(weights=weights)
    model.classifier = nn.Linear(model.classifier.in_features, 2)
    model.to(device)

    n0, n1 = count(train_items)
    cw = torch.tensor([len(train_items) / (2 * max(n0, 1)), len(train_items) / (2 * max(n1, 1))], dtype=torch.float32, device=device)
    loss_fn = nn.CrossEntropyLoss(weight=cw)
    opt = torch.optim.Adam(model.parameters(), lr=a.lr)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="max", factor=0.5, patience=1)

    def predict(dl):
        model.eval()
        ys, ps = [], []
        with torch.no_grad():
            for x, y in dl:
                ps += torch.softmax(model(x.to(device)), 1)[:, 1].cpu().tolist()
                ys += y.tolist()
        return ys, ps

    a.out.mkdir(exist_ok=True)
    best, best_state, history = -1.0, None, []
    for ep in range(1, a.epochs + 1):
        model.train()
        t0, run = time.time(), 0.0
        for i, (x, y) in enumerate(dl_train, 1):
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            loss = loss_fn(model(x), y)
            loss.backward()
            opt.step()
            run += loss.item()
            if i % 20 == 0:
                print(f"  epoch {ep} batch {i}/{len(dl_train)} loss {run / i:.4f}")
        yv, pv = predict(dl_val)
        m = binary_metrics(yv, pv)
        sched.step(m["f1"])
        history.append(dict(epoch=ep, train_loss=run / len(dl_train), **{f"val_{k}": v for k, v in m.items() if k in ("accuracy", "precision", "recall", "f1", "auc")}))
        print(f"Epoch {ep}/{a.epochs}  loss {run / len(dl_train):.4f}  val acc {m['accuracy']:.3f}  prec {m['precision']:.3f}  "
              f"rec {m['recall']:.3f}  F1 {m['f1']:.3f}  AUC {m['auc']:.3f}  ({time.time() - t0:.0f}s)")
        if m["f1"] > best:
            best, best_state = m["f1"], {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    yv, pv = predict(dl_val)
    thr = best_threshold(yv, pv)  # chosen on validation data only
    yt, pt = predict(dl_test)
    test = binary_metrics(yt, pt, thr)
    print(f"\nTEST (threshold {thr:.2f}, chosen on validation)  cases {len(yt)}")
    print(f"  accuracy {test['accuracy']:.3f}  precision {test['precision']:.3f}  recall {test['recall']:.3f}  "
          f"F1 {test['f1']:.3f}  AUC {test['auc']:.3f}")
    print(f"  confusion: TP {test['tp']}  FP {test['fp']}  FN {test['fn']}  TN {test['tn']}")

    ckpt = a.out / "pneumonia_densenet121.pt"
    torch.save({"state_dict": best_state, "classes": CLASSES, "threshold": thr, "img_size": a.size, "arch": "densenet121",
                "trained_on": "Kaggle chest-xray-pneumonia (pediatric, NORMAL vs PNEUMONIA)"}, ckpt)
    (a.out / "pneumonia_training_report.json").write_text(json.dumps(
        dict(args={k: str(v) for k, v in vars(a).items()}, history=history, test=test,
             counts=dict(train=len(train_items), val=len(val_items), test=len(test_items))), indent=2))
    print(f"\nSaved {ckpt}\nRestart the app (python app.py). The header badge will show the fine-tuned model.")


if __name__ == "__main__":
    main()
