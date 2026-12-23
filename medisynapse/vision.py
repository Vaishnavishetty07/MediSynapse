"""Image branch: chest X-ray feature extraction and pathology localisation.

Two engines share one interface:

* ``XrvEngine``       DenseNet-121 pre-trained on public chest X-ray sets
                      (torchxrayvision) with Grad-CAM localisation. Used
                      automatically when torch and torchxrayvision are installed.
* ``HeuristicEngine`` A classical image-analysis engine (numpy, scipy, Pillow).
                      It works on the bundled synthetic phantoms and gives
                      the dashboard something real to render offline. It is
                      NOT a trained model and must not be used on patients.
"""
from __future__ import annotations

import base64
import io
import math
import os
import time

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage as ndi

from . import phantom as P

N = 256  # analysis resolution
DISPLAY = 512

LABELS = {
    "pneumonia": "Pneumonia",
    "consolidation": "Consolidation",
    "effusion": "Pleural effusion",
    "cardiomegaly": "Cardiomegaly",
    "edema": "Pulmonary oedema",
    "nodule": "Pulmonary nodule",
    "mass": "Lung mass",
    "pneumothorax": "Pneumothorax",
    "atelectasis": "Atelectasis",
    "emphysema": "Emphysema",
    "fibrosis": "Fibrosis",
    "infiltration": "Infiltration",
    "lung_opacity": "Lung opacity",
    "pleural_thickening": "Pleural thickening",
    "enlarged_cardiomediastinum": "Enlarged cardiomediastinum",
    "hernia": "Hiatal hernia",
    "fracture": "Rib fracture",
    "lung_lesion": "Lung lesion",
}

XRV_MAP = {
    "Pneumonia": "pneumonia", "Consolidation": "consolidation", "Effusion": "effusion",
    "Cardiomegaly": "cardiomegaly", "Edema": "edema", "Nodule": "nodule", "Mass": "mass",
    "Pneumothorax": "pneumothorax", "Atelectasis": "atelectasis", "Emphysema": "emphysema",
    "Fibrosis": "fibrosis", "Infiltration": "infiltration", "Lung Opacity": "lung_opacity",
    "Pleural_Thickening": "pleural_thickening",
    "Enlarged Cardiomediastinum": "enlarged_cardiomediastinum", "Hernia": "hernia",
    "Fracture": "fracture", "Lung Lesion": "lung_lesion",
}


# ---------------------------------------------------------------- image intake
def load_gray(raw: bytes, filename: str = "") -> np.ndarray:
    """Decode PNG/JPEG/BMP (or DICOM when pydicom is installed) to float [0, 1]."""
    if filename.lower().endswith((".dcm", ".dicom")) or raw[128:132] == b"DICM":
        try:
            import pydicom  # type: ignore
        except ImportError as exc:
            raise ValueError("DICOM support needs `pip install pydicom`.") from exc
        ds = pydicom.dcmread(io.BytesIO(raw))
        a = ds.pixel_array.astype(np.float32)
        if getattr(ds, "PhotometricInterpretation", "") == "MONOCHROME1":
            a = a.max() - a
    else:
        try:
            img = Image.open(io.BytesIO(raw))
            img.load()
        except Exception as exc:
            raise ValueError("That file is not a readable image. Use PNG, JPEG, BMP or DICOM.") from exc
        if img.mode in ("I;16", "I"):
            a = np.asarray(img, dtype=np.float32)
        else:
            a = np.asarray(img.convert("L"), dtype=np.float32)
    lo, hi = np.percentile(a, [1, 99])
    if hi - lo < 1e-6:
        raise ValueError("The image has no contrast, so there is nothing to analyse.")
    return np.clip((a - lo) / (hi - lo), 0, 1)


def square_resize(a: np.ndarray, size: int) -> np.ndarray:
    h, w = a.shape
    s = max(h, w)
    pad = np.full((s, s), np.median(a[:: max(1, h // 32), :: max(1, w // 32)]), dtype=np.float32)
    pad[(s - h) // 2:(s - h) // 2 + h, (s - w) // 2:(s - w) // 2 + w] = a
    im = Image.fromarray((pad * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255


def to_data_uri(arr_u8: np.ndarray, mode: str = "L", fmt: str = "PNG") -> str:
    buf = io.BytesIO()
    Image.fromarray(arr_u8, mode).save(buf, fmt, optimize=True)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()


def heat_to_rgba(heat: np.ndarray) -> str:
    """Amber to red colour ramp with alpha following intensity."""
    h = np.clip(heat, 0, 1)
    h = np.asarray(Image.fromarray((h * 255).astype(np.uint8)).resize((N, N), Image.BICUBIC),
                   dtype=np.float32) / 255
    r = np.full_like(h, 255)
    g = 190 - 120 * h
    b = 60 - 20 * h
    a = np.clip((h - 0.12) / 0.88, 0, 1) ** 0.85 * 215
    rgba = np.stack([r, g, b, a], -1).astype(np.uint8)
    return to_data_uri(rgba, "RGBA")


def heat_to_gray(heat: np.ndarray, size: int = 512) -> str:
    """Heat intensity as an 8-bit grayscale PNG. The browser colours it, so the clinician can change the threshold,
    opacity and contour lines without another round trip. Smoothed so a 7x7 Grad-CAM grid does not look blocky."""
    h = np.clip(np.asarray(heat, dtype=np.float32), 0, 1)
    h = np.asarray(Image.fromarray((h * 255).astype(np.uint8)).resize((size, size), Image.BICUBIC), dtype=np.float32) / 255
    h = ndi.gaussian_filter(h, size / 170)
    m = h.max()
    if m > 1e-6:
        h = h / m
    return to_data_uri((np.clip(h, 0, 1) * 255).astype(np.uint8), "L")


# ---------------------------------------------------------------- engine base
def _sigmoid(v):
    return float(1 / (1 + np.exp(-v)))


def _norm_heat(h: np.ndarray) -> np.ndarray:
    h = np.clip(h, 0, None)
    m = h.max()
    return h / m if m > 1e-6 else h


def _bbox(heat: np.ndarray, thr: float = 0.4):
    ys, xs = np.where(heat >= thr)
    if len(xs) == 0:
        return [0.0, 0.0, 0.0, 0.0]
    return [float(xs.min() / (N - 1)), float(ys.min() / (N - 1)),
            float(xs.max() / (N - 1)), float(ys.max() / (N - 1))]


# ---------------------------------------------------------------- heuristic engine
class HeuristicEngine:
    name = "Heuristic demo engine"
    kind = "heuristic"
    description = ("Classical image analysis tuned on bundled synthetic phantoms. "
                   "Not a trained model; do not use on patient images.")

    def __init__(self):
        yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / (N - 1)
        self.x, self.y = xx, yy
        medial = np.abs(self.x - 0.5) > 0.075  # keep the mediastinum and spine out of the lung fields
        # shrink the prior ellipses so rib cage and chest-wall edges never enter the lung fields
        self.R = self._ell(*self._shrink(P.RIGHT_LUNG, 0.88)) & medial
        self.L = self._ell(*self._shrink(P.LEFT_LUNG, 0.88)) & medial
        self.lungs_all = self.R | self.L
        self.prior = self._prior_map()

    @staticmethod
    def _shrink(e, k):
        cx, cy, rx, ry = e
        return cx, cy, rx * k, ry * k

    def _ell(self, cx, cy, rx, ry):
        return (((self.x - cx) / rx) ** 2 + ((self.y - cy) / ry) ** 2) <= 1

    def _prior_map(self):
        """Expected extra density in a normal film, relative to the upper lung zones."""
        p = np.zeros((N, N), np.float32)
        sig = lambda a, c, w: 1 / (1 + np.exp(-(a - c) / w))
        p += (self.x < 0.5) * 0.085 * sig(self.y, 0.63, 0.03)   # right base: diaphragm
        p += (self.x >= 0.5) * 0.22 * sig(self.y, 0.60, 0.045)  # left base: heart border and diaphragm
        for hx in (0.405, 0.595):  # hila
            p += np.exp(-(((self.x - hx) / 0.035) ** 2 + ((self.y - 0.42) / 0.05) ** 2) / 2) * 0.10
        return p

    @staticmethod
    def _blur(a, s):
        return ndi.gaussian_filter(a, s)

    def run(self, gray512: np.ndarray) -> dict:
        im = np.asarray(Image.fromarray((gray512 * 255).astype(np.uint8)).resize((N, N), Image.BILINEAR),
                        dtype=np.float32) / 255
        im = self._blur(im, 1.5)

        ctr, (hx0, hx1), (tx0, tx1) = self._ctr(im)
        heart = self._ell((hx0 + hx1) / 2, 0.645, (hx1 - hx0) / 2 + 0.02, 0.13)
        lungs = self.lungs_all & ~heart
        ref = float(np.median(im[lungs & (self.y < 0.40)]))
        resid = im - ref - self.prior
        E = np.clip(resid, 0, None) * lungs

        out: dict[str, dict] = {}
        comps, n = ndi.label(E > 0.18)
        near_heart = ndi.binary_dilation(heart, iterations=4)
        cons_best = effusion_best = nodule_best = None
        cons_all = []
        for i in range(1, n + 1):
            m = comps == i
            area = m.sum() / (N * N)
            if area < 0.0015:
                continue
            ys, xs = np.where(m)
            w, h = (xs.max() - xs.min() + 1) / N, (ys.max() - ys.min() + 1) / N
            fill = m.sum() / (w * h * N * N)
            peak = float(E[m].max())
            cx_, cy = xs.mean() / (N - 1), ys.mean() / (N - 1)
            aspect = w / max(h, 1e-6)
            cand = dict(mask=m, area=area, w=w, h=h, fill=fill, peak=peak, cy=cy)
            if area > 0.008 and peak > 0.3 and ys.max() / (N - 1) > 0.64 and self._peaks_at_base(E, m):
                if effusion_best is None or area > effusion_best["area"]:
                    effusion_best = cand
                continue
            if (m & near_heart).sum() / m.sum() > 0.15:
                continue  # heart border, not parenchyma
            if aspect < 0.55 and abs(cx_ - 0.5) < 0.12:
                continue  # paracardiac / perihilar strip, handled by the oedema score
            if area < 0.0065 and fill > 0.55 and 0.6 < aspect < 1.7:
                if nodule_best is None or peak > nodule_best["peak"]:
                    nodule_best = cand
            elif area >= 0.005:
                cons_all.append(cand)
                if cons_best is None or area * peak > cons_best["area"] * cons_best["peak"]:
                    cons_best = cand

        if cons_best:
            # keep every qualifying region, so a bilateral pattern is marked on both lungs and not just its largest patch
            union = np.zeros_like(cons_best["mask"])
            for c in cons_all:
                if c["area"] * c["peak"] >= 0.25 * cons_best["area"] * cons_best["peak"]:
                    union |= c["mask"]
            heat = _norm_heat(self._blur(E * union, 3))
            p = _sigmoid((cons_best["peak"] - 0.24) / 0.035)
            out["consolidation"] = dict(p=p, heat=heat)
            out["pneumonia"] = dict(p=p * 0.82, heat=heat)
        if effusion_best:
            ys_, _ = np.where(effusion_best["mask"])
            cut = ys_.min() + 0.4 * (ys_.max() - ys_.min())  # fluid pools at the base
            lower = effusion_best["mask"] & (np.arange(N)[:, None] >= cut)
            heat = _norm_heat(self._blur(E * lower, 3))
            out["effusion"] = dict(p=_sigmoid((effusion_best["peak"] - 0.24) / 0.04), heat=heat)
        if nodule_best:
            heat = _norm_heat(self._blur(E * nodule_best["mask"], 2.0))
            out["nodule"] = dict(p=_sigmoid((nodule_best["peak"] - 0.20) / 0.03) * 0.92, heat=heat)

        heart_heat = np.exp(-(((self.x - (hx0 + hx1) / 2) / max((hx1 - hx0) / 2.2, 1e-3)) ** 2
                              + ((self.y - 0.645) / 0.085) ** 2) / 2)
        out["cardiomegaly"] = dict(p=_sigmoid((ctr - 0.47) / 0.02), heat=_norm_heat(heart_heat), ctr=float(ctr))

        # oedema: bilateral perihilar haze beyond the expected hilar markings
        cores = []
        for hx, lung in ((0.40, self.R), (0.60, self.L)):
            core = self._ell(hx, 0.44, 0.06, 0.10) & lung
            cores.append(float(resid[core].mean()) if core.sum() > 20 else 0.0)
        edema_score = min(cores)
        heat = sum(np.exp(-(((self.x - hx) / 0.07) ** 2 + ((self.y - 0.45) / 0.11) ** 2) / 2)
                   for hx in (0.40, 0.60))
        out["edema"] = dict(p=_sigmoid((edema_score - 0.08) / 0.015), heat=_norm_heat(heat * self.lungs_all),
                            perihilar=edema_score)

        for v in out.values():
            v["p"] = 0.03 + 0.94 * v["p"]  # a rule-based score should never read as certainty
            v["bbox"] = _bbox(v["heat"], 0.38)
            v["extent"] = float((v["heat"] > 0.38).mean())
        out["_meta"] = dict(ctr=float(ctr), ref=ref)
        return out

    @staticmethod
    def _peaks_at_base(E, m):
        """Effusions are densest at the base of the lung; focal consolidations peak inside it."""
        ys, _ = np.where(m)
        top, bot = ys.min(), ys.max()
        if bot - top < 6:
            return False
        rows = np.array([E[r][m[r]].mean() if m[r].any() else 0 for r in range(top, bot + 1)])
        return (np.argmax(rows) / max(len(rows) - 1, 1)) > 0.7

    def _ctr(self, im):
        # thoracic width: steepest bright-to-dark edge on each side of the lung fields
        rows = self._blur(im[int(0.33 * N):int(0.52 * N)].mean(0), 2)
        g = np.gradient(rows)
        # search only the outer band, where the chest wall is. Haze inside the lung can make a steeper edge further in.
        x_r = int(np.argmin(g[int(0.08 * N):int(0.20 * N)])) + int(0.08 * N)
        x_l = int(np.argmax(g[int(0.80 * N):int(0.92 * N)])) + int(0.80 * N)
        # heart width: widest bright run through the cardiac band, bounded around the midline
        band = self._blur(im[int(0.55 * N):int(0.61 * N)].mean(0), 1.5)
        lo, hi = np.percentile(band, 8), np.percentile(band, 92)
        thr = (lo + hi) / 2
        cx = int(0.56 * N)
        left = cx
        while left > int(0.30 * N) and band[left] > thr:
            left -= 1
        right = cx
        while right < int(0.80 * N) and band[right] > thr:
            right += 1
        width = max(x_l - x_r, 1)
        return (right - left) / width, (left / N, right / N), (x_r / N, x_l / N)


# ---------------------------------------------------------------- torchxrayvision engine
class XrvEngine:
    kind = "densenet"
    name = "DenseNet-121 (torchxrayvision)"
    description = "DenseNet-121 trained on public chest X-ray datasets, with Grad-CAM localisation."

    def __init__(self, weights: str = "densenet121-res224-all"):
        import torch  # noqa: F401
        import torchxrayvision as xrv

        self.torch = torch
        self.xrv = xrv
        self.model = xrv.models.DenseNet(weights=weights).eval()
        self.paths = list(self.model.pathologies)

    def run(self, gray512: np.ndarray) -> dict:
        torch, xrv = self.torch, self.xrv
        small = np.asarray(Image.fromarray((gray512 * 255).astype(np.uint8)).resize((224, 224), Image.BILINEAR),
                           dtype=np.float32)
        x = torch.from_numpy(xrv.datasets.normalize(small, 255)[None, None].astype(np.float32))
        feats = {}

        def fwd_hook(_m, _i, o):
            feats["a"] = o
            o.register_hook(lambda g: feats.__setitem__("g", g))

        h = self.model.features.register_forward_hook(fwd_hook)
        x.requires_grad_(True)
        logits = self.model(x)
        h.remove()
        probs = logits[0].detach().cpu().numpy()
        out: dict[str, dict] = {}
        ranked = [i for i in np.argsort(-probs) if self.paths[i] in XRV_MAP and self.paths[i]]
        for rank, i in enumerate(ranked):
            key = XRV_MAP[self.paths[i]]
            p = float(np.clip(probs[i], 0, 1))
            entry = dict(p=p)
            if rank < 4 and p > 0.25:
                feats.pop("g", None)
                self.model.zero_grad()
                logits[0, i].backward(retain_graph=True)
                g, a = feats.get("g"), feats["a"]
                if g is not None:
                    wgt = g.mean(dim=(2, 3), keepdim=True)
                    cam = torch.relu((wgt * a).sum(1))[0].detach().cpu().numpy()
                    cam = np.asarray(Image.fromarray(cam).resize((N, N), Image.BICUBIC), dtype=np.float32)
                    entry["heat"] = _norm_heat(cam) ** 1.3
                    entry["bbox"] = _bbox(entry["heat"], 0.5)
                    entry["extent"] = float((entry["heat"] > 0.5).mean())
            if "heat" not in entry:
                entry.update(heat=np.zeros((N, N), np.float32), bbox=[0, 0, 0, 0], extent=0.0)
            out[key] = entry
        out["_meta"] = {}
        return out


# ---------------------------------------------------------------- fine-tuned engine (train_pneumonia.py)
class FineTunedEngine:
    """DenseNet-121 fine-tuned by train_pneumonia.py on the Kaggle pneumonia set. Reports pneumonia only."""
    kind = "densenet"
    name = "DenseNet-121 fine-tuned on Kaggle pneumonia (pneumonia only)"
    description = ("DenseNet-121 fine-tuned on pediatric chest X-rays labelled NORMAL or PNEUMONIA. It can only report "
                   "pneumonia and is not validated on adult films.")

    def __init__(self, path):
        import torch
        import torchvision

        self.torch = torch
        ck = torch.load(path, map_location="cpu")
        m = torchvision.models.densenet121(weights=None)
        m.classifier = torch.nn.Linear(m.classifier.in_features, 2)
        m.load_state_dict(ck["state_dict"])
        self.model = m.eval()
        self.size = int(ck.get("img_size", 224))
        self.thr = float(ck.get("threshold", 0.5))

    def run(self, gray512: np.ndarray) -> dict:
        torch = self.torch
        F = torch.nn.functional
        small = np.asarray(Image.fromarray((gray512 * 255).astype(np.uint8)).resize((self.size, self.size), Image.BILINEAR),
                           dtype=np.float32) / 255
        x = torch.from_numpy(small)[None, None].repeat(1, 3, 1, 1)
        mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        x = (x - mean) / std
        feats = self.model.features(x)
        pooled = F.adaptive_avg_pool2d(F.relu(feats), 1).flatten(1)
        logits = self.model.classifier(pooled)
        p_raw = float(torch.softmax(logits, 1)[0, 1])
        grad = torch.autograd.grad(logits[0, 1], feats)[0]
        cam = F.relu((grad.mean(dim=(2, 3), keepdim=True) * feats).sum(1))[0].detach().numpy()
        cam = np.asarray(Image.fromarray(cam).resize((N, N), Image.BICUBIC), dtype=np.float32)
        heat = _norm_heat(cam) ** 1.3
        # re-centre so the threshold chosen on validation data sits at 0.5
        z = math.log(max(p_raw, 1e-4) / max(1 - p_raw, 1e-4)) - math.log(max(self.thr, 1e-4) / max(1 - self.thr, 1e-4))
        p = float(1 / (1 + math.exp(-z)))
        entry = dict(p=p, heat=heat, bbox=_bbox(heat, 0.5), extent=float((heat > 0.5).mean()))
        return {"pneumonia": dict(entry), "consolidation": dict(entry), "_meta": {"raw_probability": p_raw}}


# ---------------------------------------------------------------- multi-class engine (train_multiclass.py)
MC_NAMES = {"covid": "covid19", "covid-19": "covid19", "covid19": "covid19", "normal": "normal",
            "viral pneumonia": "viral", "viral": "viral", "bacterial pneumonia": "bacterial", "bacterial": "bacterial",
            "pneumonia": "bacterial", "lung opacity": "lung_opacity"}


class MultiClassEngine:
    """DenseNet-121 fine-tuned by train_multiclass.py to separate COVID-19, normal, viral and bacterial pneumonia.
    It does not draw heatmaps; it supplies class probabilities for the differential step."""
    kind = "multiclass"
    name = "DenseNet-121 multi-class (COVID-19, viral, bacterial, normal)"

    def __init__(self, path):
        import torch
        import torchvision

        self.torch = torch
        ck = torch.load(path, map_location="cpu")
        self.classes = list(ck["classes"])
        m = torchvision.models.densenet121(weights=None)
        m.classifier = torch.nn.Linear(m.classifier.in_features, len(self.classes))
        m.load_state_dict(ck["state_dict"])
        self.model = m.eval()
        self.size = int(ck.get("img_size", 224))
        self.keys = [MC_NAMES.get(c.strip().lower().replace("_", " ")) for c in self.classes]
        self.name = f"DenseNet-121 multi-class ({', '.join(self.classes)})"

    def run(self, gray512: np.ndarray) -> dict:
        torch = self.torch
        small = np.asarray(Image.fromarray((gray512 * 255).astype(np.uint8)).resize((self.size, self.size), Image.BILINEAR),
                           dtype=np.float32) / 255
        x = torch.from_numpy(small)[None, None].repeat(1, 3, 1, 1)
        x = (x - torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)) / torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        with torch.no_grad():
            p = torch.softmax(self.model(x), 1)[0].numpy()
        out: dict = {}
        for k, v in zip(self.keys, p):
            if k:
                out[k] = out.get(k, 0.0) + float(v)
        return out


_MC = None
_MC_TRIED = False


def get_multiclass():
    """The trained multi-class model, or None. Path: MEDISYNAPSE_MULTICLASS or models/cxr_multiclass_densenet121.pt."""
    global _MC, _MC_TRIED
    if _MC_TRIED:
        return _MC
    _MC_TRIED = True
    path = Path(os.environ.get("MEDISYNAPSE_MULTICLASS", Path(__file__).resolve().parent.parent / "models" / "cxr_multiclass_densenet121.pt"))
    if path.exists():
        try:
            _MC = MultiClassEngine(path)
        except Exception:
            _MC = None
    return _MC


_ENGINE = None


def get_engine(force: str | None = None):
    """Return the best available engine. `force` may be 'heuristic'."""
    global _ENGINE
    if _ENGINE is not None and force is None:
        return _ENGINE
    if force != "heuristic":
        weights = Path(os.environ.get("MEDISYNAPSE_WEIGHTS", Path(__file__).resolve().parent.parent / "models" / "pneumonia_densenet121.pt"))
        if weights.exists():
            try:
                _ENGINE = FineTunedEngine(weights)
                return _ENGINE
            except Exception:
                pass
        try:
            _ENGINE = XrvEngine()
            return _ENGINE
        except Exception:
            pass
    _ENGINE = HeuristicEngine()
    return _ENGINE


def analyse(raw: bytes, filename: str = ""):
    t0 = time.perf_counter()
    g = square_resize(load_gray(raw, filename), DISPLAY)
    engine = get_engine()
    res = engine.run(g)
    mc = get_multiclass()
    if mc is not None:
        try:
            res["_multiclass"] = mc.run(g)
        except Exception:
            pass
    return g, res, engine, (time.perf_counter() - t0) * 1000
