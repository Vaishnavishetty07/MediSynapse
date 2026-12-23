"""Procedural chest radiograph phantoms.

These are synthetic drawings, not patient images. They exist so the full
pipeline and dashboard can be tried without any dataset download. Every
sample carries a labelled ground truth, which the smoke test uses to check
the demo engine.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFilter

SIZE = 512

# Prior anatomy in normalised image coordinates (x right, y down).
# The patient's right lung sits on the LEFT of the image (radiological convention).
RIGHT_LUNG = (0.30, 0.46, 0.145, 0.27)
LEFT_LUNG = (0.70, 0.46, 0.15, 0.26)
HEART_CENTER = (0.56, 0.64)
HEART_RY = 0.115


def _grid(n=SIZE):
    y, x = np.mgrid[0:n, 0:n].astype(np.float32) / (n - 1)
    return x, y


def _ell(x, y, cx, cy, rx, ry, soft=0.025):
    d = np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
    return 1.0 / (1.0 + np.exp(np.clip(-(1.0 - d) / (soft / min(rx, ry)), -50, 50)))


def _gauss(x, y, cx, cy, sx, sy=None):
    sy = sy or sx
    return np.exp(-(((x - cx) / sx) ** 2 + ((y - cy) / sy) ** 2) / 2)


def build(findings: tuple = (), seed: int = 7) -> np.ndarray:
    """Return a float image in [0, 1]. `findings` may hold:
    consolidation, effusion, cardiomegaly, edema, nodule."""
    rng = np.random.default_rng(seed)
    x, y = _grid()

    img = np.full_like(x, 0.05)
    torso = _ell(x, y, 0.5, 0.64, 0.44, 0.62, 0.03)
    img += torso * 0.42

    # spine / mediastinum
    img += np.exp(-((x - 0.5) / 0.03) ** 2) * 0.16 * torso
    img += np.exp(-((x - 0.5) / 0.012) ** 2) * 0.05 * torso

    rl = _ell(x, y, *RIGHT_LUNG)
    ll = _ell(x, y, *LEFT_LUNG)
    lungs = np.clip(rl + ll, 0, 1)
    img -= lungs * 0.34

    # soft vascular texture inside the lungs
    tex = rng.normal(0, 1, (SIZE, SIZE)).astype(np.float32)
    tex = np.asarray(Image.fromarray(((tex - tex.min()) / np.ptp(tex) * 255).astype(np.uint8))
                     .filter(ImageFilter.GaussianBlur(7))).astype(np.float32) / 255
    tex = (tex - tex.mean()) / (tex.std() + 1e-6)
    img += lungs * tex * 0.012

    # hila
    for hx in (0.405, 0.595):
        img += _gauss(x, y, hx, 0.42, 0.035, 0.05) * 0.10 * lungs

    # heart
    heart_rx = 0.145
    if "cardiomegaly" in findings:
        heart_rx = 0.185
    hc = _ell(x, y, HEART_CENTER[0] + (0.01 if "cardiomegaly" in findings else 0), HEART_CENTER[1],
              heart_rx, HEART_RY, 0.02)
    img = img * (1 - hc) + np.maximum(img, 0.66) * hc

    # ribs: descending arcs, brighter than lung, visible across the field
    for k in range(9):
        y0 = 0.10 + 0.07 * k
        curve = y0 + 0.30 * np.abs(x - 0.5) ** 1.2
        img += np.exp(-((y - curve) / 0.0065) ** 2) * 0.05 * torso
    # clavicles
    for sign in (-1, 1):
        cl = 0.205 - 0.05 * (np.abs(x - 0.5) / 0.4)
        img += np.exp(-((y - cl) / 0.007) ** 2) * 0.09 * torso * (np.sign(x - 0.5) == sign)

    # diaphragm shadow under the lungs
    img += _gauss(x, y, 0.5, 0.80, 0.34, 0.04) * 0.10 * torso

    if "consolidation" in findings:
        img += _gauss(x, y, 0.25, 0.605, 0.052, 0.062) * 0.34 * rl
    if "covid" in findings:
        # bilateral, peripheral, lower-zone patchy ground-glass: hazier and wider than a lobar consolidation
        for (cx, cy, sx, sy, a) in ((0.190, 0.585, 0.034, 0.085, 0.26), (0.225, 0.455, 0.030, 0.060, 0.20),
                                    (0.215, 0.675, 0.050, 0.032, 0.24), (0.820, 0.580, 0.032, 0.085, 0.26),
                                    (0.790, 0.455, 0.030, 0.060, 0.20), (0.800, 0.675, 0.045, 0.030, 0.24)):
            img += _gauss(x, y, cx, cy, sx, sy) * a * lungs
    if "effusion" in findings:
        level = 0.70 - 0.11 * np.clip((x - 0.60) / 0.22, 0, 1)
        fill = 1 / (1 + np.exp(-(y - level) / 0.012))
        img += fill * ll * 0.30
    if "edema" in findings:
        for hx in (0.40, 0.60):
            img += _gauss(x, y, hx, 0.45, 0.065, 0.10) * 0.15 * lungs
    if "nodule" in findings:
        img += _ell(x, y, 0.245, 0.285, 0.026, 0.026, 0.01) * 0.30

    img = np.clip(img, 0, 1)
    pil = Image.fromarray((img * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.1))
    arr = np.asarray(pil).astype(np.float32) / 255
    arr += rng.normal(0, 0.011, arr.shape)
    return np.clip(arr, 0, 1)


SAMPLES = {
    "normal": {
        "title": "Routine pre-op film",
        "blurb": "No complaints, clear film",
        "findings": (),
        "truth": [],
        "age": 34, "sex": "F",
        "symptoms": "34 year old woman, no cough, no fever, no chest pain and no shortness of breath. "
                    "Pre-operative screening film before a minor procedure.",
    },
    "pneumonia": {
        "title": "Fever and productive cough",
        "blurb": "Right lower zone opacity",
        "findings": ("consolidation",),
        "truth": ["consolidation", "pneumonia"],
        "age": 58, "sex": "M",
        "symptoms": "58 year old man with 4 days of fever up to 39 C, productive cough with yellow sputum, "
                    "shortness of breath on stairs and right-sided pleuritic chest pain. No haemoptysis. "
                    "Ex-smoker, stopped 10 years ago.",
    },
    "covid": {
        "title": "Dry cough, lost sense of smell",
        "blurb": "Patchy haze at both lung edges",
        "findings": ("covid",),
        "truth": ["pneumonia", "covid19"],
        "age": 46, "sex": "F",
        "symptoms": "46 year old woman, 5 days of fever, dry cough, body aches and loss of taste and smell. "
                    "Tested positive for COVID-19 on a home test yesterday. Mild shortness of breath on stairs. "
                    "No sputum and no chest pain.",
    },
    "heart_failure": {
        "title": "Breathless with swollen ankles",
        "blurb": "Enlarged heart, fluid, left effusion",
        "findings": ("cardiomegaly", "edema", "effusion"),
        "truth": ["cardiomegaly", "edema", "effusion"],
        "age": 72, "sex": "F",
        "symptoms": "72 year old woman with 3 weeks of progressive breathlessness, needs 3 pillows to sleep, "
                    "wakes at night gasping for air, ankle swelling and a dry cough. No fever. "
                    "History of hypertension.",
    },
    "nodule": {
        "title": "Smoker with weight loss",
        "blurb": "Right upper zone nodule",
        "findings": ("nodule",),
        "truth": ["nodule"],
        "age": 67, "sex": "M",
        "symptoms": "67 year old man, 40 pack-year smoker, persistent cough for 6 weeks, unintentional weight loss "
                    "of 5 kg over 2 months and one episode of blood-streaked sputum. No fever. "
                    "Night sweats occasionally.",
    },
}


def sample_png(sample_id: str) -> bytes:
    spec = SAMPLES[sample_id]
    arr = build(spec["findings"], seed=11 + len(sample_id))
    buf = io.BytesIO()
    Image.fromarray((arr * 255).astype(np.uint8), "L").save(buf, "PNG")
    return buf.getvalue()


if __name__ == "__main__":
    for sid in SAMPLES:
        open(f"/tmp/{sid}.png", "wb").write(sample_png(sid))
    print("written", list(SAMPLES))
