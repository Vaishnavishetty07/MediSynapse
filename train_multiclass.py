"""Train a multi-class chest X-ray model that can say COVID-19, viral pneumonia, bacterial pneumonia or normal.

Why: the public weights (torchxrayvision) and the Kaggle pneumonia fine-tune have no COVID-19 output, so a COVID-19 film
comes out as "pneumonia". This model gives the app a real COVID-19 probability. Until it exists, the app uses a
pattern-based estimate (medisynapse/differential.py) and says so on screen.

    pip install -r requirements-models.txt
    python train_multiclass.py path/to/dataset                   # full run
    python train_multiclass.py path/to/dataset --limit 60        # quick check: 60 images per class, 1 epoch

Dataset layout: one folder per class, images anywhere below it.

    dataset/COVID/images/*.png
    dataset/Normal/images/*.png
    dataset/Viral Pneumonia/images/*.png
    dataset/Bacterial Pneumonia/*.jpeg        (optional; for example the "person123_bacteria_456" films from the Kaggle set)

That is the layout of the "COVID-19 Radiography Database" on Kaggle (COVID, Normal, Viral Pneumonia, Lung_Opacity). Folders
named "masks" are ignored. Use --classes to pick folders. Add a Bacterial Pneumonia folder if you want that class,
otherwise the app treats the pneumonia family as COVID-19 versus viral only.

Writes models/cxr_multiclass_densenet121.pt and models/multiclass_training_report.json. The app loads them on start.

Read this before trusting the result
  * These collections were assembled from many hospitals. COVID-19, normal and pneumonia films often come from DIFFERENT
    sources, so a network can score well by recognising the source (borders, markers, image style) instead of the lungs.
    Test on films from a hospital that is not in the training data before you believe any number.
  * The collection has no patient IDs, so the split here is random by image. Films of one patient can sit on both sides,
    which flatters the score. Where file names carry a patient key (person123_...), the split is grouped by patient.
  * Nothing here is validated for clinical use.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import time
from pathlib import Path

EXT = {".jpg", ".jpeg", ".png"}


def collect(root: Path, only: list | None) -> tuple:
    """Return ([(path, class_index)], class_names). Class = first folder below root."""
    names = sorted(d.name for d in root.iterdir() if d.is_dir() and d.name.lower() not in {"masks", "__macosx"})
    if only:
        wanted = {c.lower() for c in only}
        names = [n for n in names if n.lower() in wanted]
    if len(names) < 2:
        raise SystemExit(f"Need at least two class folders under {root}. Found: {names}")
    items = []
    for i, n in enumerate(names):
        for f in sorted((root / n).rglob("*")):
            if f.suffix.lower() in EXT and "masks" not in {p.lower() for p in f.parts}:
                items.append((f, i))
    return items, names


def group_id(path: Path) -> str:
    m = re.search(r"person(\d+)", path.name, re.I)
    return "p" + m.group(1) if m else str(path)


def stratified_split(items: list, n_classes: int, val_frac: float, test_frac: float, seed: int) -> tuple:
    """Split by group inside each class so patient-keyed names never straddle the split."""
    rng = random.Random(seed)
    train, val, test = [], [], []
    for c in range(n_classes):
        pool = [it for it in items if it[1] == c]
        groups = sorted({group_id(p) for p, _ in pool})
        rng.shuffle(groups)
        n_test, n_val = int(len(groups) * test_frac), int(len(groups) * val_frac)
        gt, gv = set(groups[:n_test]), set(groups[n_test:n_test + n_val])
        for it in pool:
            g = group_id(it[0])
            (test if g in gt else val if g in gv else train).append(it)
    return train, val, test


def per_class_metrics(y: list, pred: list, n: int) -> dict:
    cm = [[0] * n for _ in range(n)]
    for a, b in zip(y, pred):
        cm[a][b] += 1
    out = {}
    for c in range(n):
        tp = cm[c][c]
        fp = sum(cm[r][c] for r in range(n)) - tp
        fn = sum(cm[c]) - tp
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        out[c] = dict(precision=p, recall=r, f1=2 * p * r / (p + r) if p + r else 0.0, support=sum(cm[c]))
    macro = sum(v["f1"] for v in out.values()) / n
    acc = sum(cm[i][i] for i in range(n)) / max(len(y), 1)
    return dict(per_class=out, macro_f1=macro, accuracy=acc, confusion=cm)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--classes", nargs="*", help="class folder names to use (default: all)")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--size", type=int, default=224)
    ap.add_argument("--val-frac", type=float, default=0.15)
    ap.add_argument("--test-frac", type=float, default=0.15)
    ap.add_argument("--limit", type=int, default=0, help="images per class for a quick check (also sets epochs to 1)")
    ap.add_argument("--no-pretrained", action="store_true")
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

    items, names = collect(a.folder, a.classes)
    if a.limit:
        rng = random.Random(a.seed)
        items = [it for c in range(len(names)) for it in rng.sample([i for i in items if i[1] == c], min(a.limit, sum(1 for i in items if i[1] == c)))]
        a.epochs = 1
    n = len(names)
    train_items, val_items, test_items = stratified_split(items, n, a.val_frac, a.test_frac, a.seed)
    cnt = lambda it: [sum(1 for _, l in it if l == c) for c in range(n)]
    print(f"Classes {names}\nTrain {cnt(train_items)}  Val {cnt(val_items)}  Test {cnt(test_items)}")
    if min(cnt(train_items)) == 0 or min(cnt(val_items)) == 0:
        raise SystemExit("A class has no training or validation images. Check the folder names and --limit.")

    norm = T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    # no horizontal flips: the heart sits on one side, and a flipped film is anatomically wrong
    tf_train = T.Compose([T.Resize((a.size + 32, a.size + 32)), T.RandomResizedCrop(a.size, scale=(0.8, 1.0)),
                          T.RandomRotation(8), T.ColorJitter(0.2, 0.2), T.ToTensor(), norm])
    tf_eval = T.Compose([T.Resize((a.size, a.size)), T.ToTensor(), norm])

    class DS(Dataset):
        def __init__(self, its, tf):
            self.its, self.tf = its, tf

        def __len__(self):
            return len(self.its)

        def __getitem__(self, i):
            p, y = self.its[i]
            return self.tf(Image.open(p).convert("RGB")), y

    mk = lambda it, tf, sh: DataLoader(DS(it, tf), batch_size=a.batch, shuffle=sh, num_workers=0)
    dl_train, dl_val, dl_test = mk(train_items, tf_train, True), mk(val_items, tf_eval, False), mk(test_items, tf_eval, False)

    weights = None if a.no_pretrained else torchvision.models.DenseNet121_Weights.DEFAULT
    model = torchvision.models.densenet121(weights=weights)
    model.classifier = nn.Linear(model.classifier.in_features, n)
    model.to(device)
    c_train = cnt(train_items)
    cw = torch.tensor([len(train_items) / (n * max(c, 1)) for c in c_train], dtype=torch.float32, device=device)
    loss_fn = nn.CrossEntropyLoss(weight=cw)
    opt = torch.optim.Adam(model.parameters(), lr=a.lr)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, mode="max", factor=0.5, patience=1)

    def predict(dl):
        model.eval()
        ys, ps = [], []
        with torch.no_grad():
            for x, y in dl:
                ps += model(x.to(device)).argmax(1).cpu().tolist()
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
        m = per_class_metrics(yv, pv, n)
        sched.step(m["macro_f1"])
        history.append(dict(epoch=ep, train_loss=run / len(dl_train), val_accuracy=m["accuracy"], val_macro_f1=m["macro_f1"]))
        print(f"Epoch {ep}/{a.epochs}  loss {run / len(dl_train):.4f}  val acc {m['accuracy']:.3f}  macro-F1 {m['macro_f1']:.3f}  ({time.time() - t0:.0f}s)")
        if m["macro_f1"] > best:
            best, best_state = m["macro_f1"], {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    yt, pt = predict(dl_test)
    test = per_class_metrics(yt, pt, n)
    print(f"\nTEST  cases {len(yt)}  accuracy {test['accuracy']:.3f}  macro-F1 {test['macro_f1']:.3f}")
    for c in range(n):
        v = test["per_class"][c]
        print(f"  {names[c]:<22} precision {v['precision']:.3f}  recall {v['recall']:.3f}  F1 {v['f1']:.3f}  (n={v['support']})")
    print("  confusion (rows = truth, columns = prediction):")
    for c in range(n):
        print(f"    {names[c]:<22} {test['confusion'][c]}")

    ckpt = a.out / "cxr_multiclass_densenet121.pt"
    torch.save({"state_dict": best_state, "classes": names, "img_size": a.size, "arch": "densenet121"}, ckpt)
    (a.out / "multiclass_training_report.json").write_text(json.dumps(
        dict(args={k: str(v) for k, v in vars(a).items()}, classes=names, history=history, test=test,
             counts=dict(train=cnt(train_items), val=cnt(val_items), test=cnt(test_items))), indent=2))
    print(f"\nSaved {ckpt}\nRestart the app. The 'COVID-19 vs pneumonia' step will show the trained model.")


if __name__ == "__main__":
    main()
