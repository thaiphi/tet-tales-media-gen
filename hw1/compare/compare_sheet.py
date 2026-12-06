"""Side-by-side sheet of every page: local RTX 5070 Ti (left) vs Nebius L40S Endpoint (right).

Run compare_metrics.py first, then:

    uv run --with pillow python compare_sheet.py

Uses Segoe UI (Windows); pass another .ttf folder as the first argument elsewhere.
"""
import json
import statistics
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
HW1 = HERE.parent
LOCAL, CLOUD = HW1 / "local" / "pages", HW1 / "pages"
ml = json.loads((HW1 / "local" / "metrics.json").read_text(encoding="utf-8"))
mc = json.loads((HW1 / "metrics.json").read_text(encoding="utf-8"))
cm = json.loads((HERE / "compare-metrics.json").read_text(encoding="utf-8"))
names = list(mc["pages"])
lat_l, lat_c = ml["latency_s"], mc["latency_s"]

fonts = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("C:/Windows/Fonts")
F, FB = str(fonts / "segoeui.ttf"), str(fonts / "segoeuib.ttf")
f_title, f_sub, f_lab, f_small = (ImageFont.truetype(FB, 44), ImageFont.truetype(F, 26),
                                  ImageFont.truetype(FB, 22), ImageFont.truetype(F, 19))
RED, BLUE, INK, GREY = (150, 40, 30), (30, 70, 140), (20, 20, 20), (70, 70, 70)

T, GAP, PAD, PAIR_GAP, LAB, HEAD = 280, 8, 40, 48, 60, 215
cols, rows = 2, 5
pair_w = T * 2 + GAP
W = PAD * 2 + cols * pair_w + (cols - 1) * PAIR_GAP
H = HEAD + rows * (T + LAB + 30) + PAD
sheet = Image.new("RGB", (W, H), (250, 246, 236))
d = ImageDraw.Draw(sheet)

d.text((PAD, 30), "My GPU vs. the cloud GPU", font=f_title, fill=INK)
d.text((PAD, 92), "B\u00e1nh Ch\u01b0ng B\u00e1nh Gi\u1ea7y \u00b7 Sana 1.6B \u00b7 same prompts, same seed (7), "
       "20 steps, 1024\u00d71024", font=f_sub, fill=GREY)
d.text((PAD, 134), f"LEFT  RTX 5070 Ti (local): median {statistics.median(lat_l):.2f} s/page", font=f_lab, fill=RED)
d.text((PAD + 560, 134), f"RIGHT  Nebius L40S Endpoint: median {statistics.median(lat_c):.2f} s/page",
       font=f_lab, fill=BLUE)
d.text((PAD, 162), f"Unrelated-page baseline: pixel diff {cm['baseline_mad_mean']:.0f}, SSIM "
       f"{cm['baseline_ssim_mean']:.2f} (max {cm['baseline_ssim_max']:.2f}).  Pixel diff 0 = identical; "
       "SSIM 1 = identical.", font=f_small, fill=GREY)

for i, n in enumerate(names):
    a = Image.open(LOCAL / f"{n}.png").convert("RGB")
    b = Image.open(CLOUD / f"{n}.png").convert("RGB")
    r, c = divmod(i, cols)
    x = PAD + c * (pair_w + PAIR_GAP)
    y = HEAD + r * (T + LAB + 30)
    d.text((x, y), n, font=f_lab, fill=INK)
    sm = cm["same_page"][n]
    d.text((x + pair_w, y + 2), f"pixel diff {sm['mad']:.1f}  \u00b7  SSIM {sm['ssim']:.2f}", font=f_small,
           fill=(180, 20, 20) if sm["ssim"] < 0.7 else INK, anchor="ra")
    sheet.paste(a.resize((T, T), Image.LANCZOS), (x, y + 32))
    sheet.paste(b.resize((T, T), Image.LANCZOS), (x + T + GAP, y + 32))
    d.rectangle((x - 1, y + 31, x + T, y + 32 + T), outline=RED, width=2)
    d.rectangle((x + T + GAP - 1, y + 31, x + pair_w, y + 32 + T), outline=BLUE, width=2)
    d.text((x, y + T + 38), f"{lat_l[i]:.2f} s", font=f_small, fill=RED)
    d.text((x + T + GAP, y + T + 38), f"{lat_c[i]:.2f} s", font=f_small, fill=BLUE)

sheet.save(HERE / "compare-local-vs-endpoint.png", optimize=True)
print(HERE / "compare-local-vs-endpoint.png")
