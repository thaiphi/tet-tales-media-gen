"""Pixel difference + SSIM between the local and the Endpoint render of each page, plus an unrelated-page baseline.

    uv run --with pillow --with numpy --with scikit-image python compare_metrics.py

Writes compare-metrics.json next to this script.
"""
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image
from skimage.metrics import structural_similarity as ssim

HERE = Path(__file__).resolve().parent
HW1 = HERE.parent
LOCAL, CLOUD = HW1 / "local" / "pages", HW1 / "pages"
names = list(json.loads((HW1 / "metrics.json").read_text(encoding="utf-8"))["pages"])


def load(p):
    return np.asarray(Image.open(p).convert("L"), dtype=np.float64)


L = {n: load(LOCAL / f"{n}.png") for n in names}
C = {n: load(CLOUD / f"{n}.png") for n in names}


def score(a, b):
    """Mean absolute grayscale difference (0 = identical, 255 = opposite) and SSIM (1 = identical)."""
    return float(np.abs(a - b).mean()), float(ssim(a, b, data_range=255))


same = {n: score(L[n], C[n]) for n in names}
base = [score(L[a], C[b]) for a, b in itertools.permutations(names, 2)]  # 90 unrelated pairs
out = {
    "same_page": {n: {"mad": round(m, 2), "ssim": round(s, 3)} for n, (m, s) in same.items()},
    "same_page_median_ssim": round(float(np.median([s for _, s in same.values()])), 3),
    "baseline_unrelated_pairs": len(base),
    "baseline_mad_mean": round(float(np.mean([m for m, _ in base])), 2),
    "baseline_ssim_mean": round(float(np.mean([s for _, s in base])), 3),
    "baseline_ssim_max": round(float(np.max([s for _, s in base])), 3),
}
(HERE / "compare-metrics.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps(out, indent=1))
