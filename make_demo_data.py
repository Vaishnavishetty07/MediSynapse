"""Create a labelled test folder from the synthetic drawings:  python make_demo_data.py [N]

Writes demo_data/ with N images and a labels.csv (with symptoms, age and sex).
Then run:  python metrics.py --images demo_data --labels demo_data/labels.csv
or use the Metrics page, "My own folder", folder name demo_data.
These are computer-drawn films, not patients.
"""
import csv
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from medisynapse import phantom

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
CLASSES = ["consolidation", "effusion", "cardiomegaly", "edema", "nodule"]
TEXT = {
    "consolidation": "{d} days of fever, productive cough and pleuritic chest pain.",
    "effusion": "Progressive breathlessness and a dry cough.",
    "cardiomegaly": "Ankle swelling and tiredness, history of hypertension.",
    "edema": "Needs three pillows to sleep and wakes at night gasping for air.",
    "nodule": "Persistent cough for 6 weeks with unintentional weight loss, long-term smoker.",
}
rng = random.Random(7)
out = Path("demo_data")
out.mkdir(exist_ok=True)
rows = []
for i in range(N):
    truth = [c for c in CLASSES if rng.random() < 0.3]
    arr = phantom.build(tuple(truth), seed=5000 + i)
    name = f"case_{i:03d}.png"
    Image.fromarray((arr * 255).astype(np.uint8), "L").save(out / name)
    text = " ".join(TEXT[c].format(d=rng.randint(2, 6)) for c in truth) or "No complaints. Routine screening."
    if "consolidation" not in truth and rng.random() < .5:
        text += " No fever."
    rows.append({"image": name, **{c: int(c in truth) for c in CLASSES}, "symptoms": text,
                 "age": rng.randint(25, 85), "sex": rng.choice("MF")})
with open(out / "labels.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["image", *CLASSES, "symptoms", "age", "sex"])
    w.writeheader()
    w.writerows(rows)
print(f"Wrote {N} images and demo_data/labels.csv")
