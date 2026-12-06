"""Homework 1: ten Tết Tales pages from one Sana Endpoint run, timed and costed as in lesson 05.

Note the clock time when you click Create on the Endpoint and pass it as --created-at: startup +
model load is measured from then until /v1/models answers (billing starts at Create). Then it
generates the ten pages, saves metrics.json and cost.json, and tells you to stop the Endpoint.

The Endpoint URL and token come from hw1/.env (BASE_URL=..., TOKEN=...), never from the course
repo's code/.env, which points at the local Sana server.

    uv run --with pillow --with requests --with certifi --with pydantic python hw1.py \
        --created-at 14:03:20 --gpu L40S --region eu-north1 --price-per-hour 0.7492 \
        --price-source "Compute pricing, preemptible gpu-l40s-a 1gpu-8vcpu-32gb, 2026-12-06"
"""
from __future__ import annotations

import argparse
import base64
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import certifi
import requests
from PIL import Image, ImageDraw

COURSE_CODE = Path(__file__).resolve().parents[2] / "production-ai-agents-for-media-generation" / "01-consistent-media-generation-on-serverless-gpus" / "code"
sys.path.insert(0, str(COURSE_CODE))
from common import asset_record, calculate_cost, setup_endpoint, wait_ready, write_json  # noqa: E402

ENV_FILE = Path(__file__).resolve().with_name(".env")
MODEL = "Efficient-Large-Model/Sana_1600M_1024px_diffusers"
STYLE = (
    "in the style of the Dong Son bronze drum tympanum engravings of ancient Vietnam: flat side-profile figures "
    "wearing tall feathered headdresses, stilt houses with boat-shaped saddle roofs, flying long-beaked Lac birds, "
    "a twelve-pointed star sun, borders of concentric circles joined by tangent lines, monochrome black line art "
    "on cream background, children's picture book"
)
NEG = (
    "pagoda, chinese architecture, japanese, curved temple roof, kimono, hanfu, photo, realistic, 3d render, shading, "
    "text, watermark, letters, native american, birthday cake, frosting, bow, ribbon, grid layout, panels, comic"
)
PAGES = [
    ("01-frame", "a grandmother and a small child sit by a big pot boiling over a wood fire on New Year's Eve, the child listening to a story"),
    ("02-challenge", "an old king on a low throne speaks to a row of young princes kneeling before him"),
    ("03-rich-princes", "princes sail long boats out to sea and hunters carry game from the forest"),
    ("04-lang-lieu", "a lonely young prince sits at the edge of a ripe rice field, thinking"),
    ("05-dream", "a glowing divine visitor appears beside a young prince sleeping on a mat at night"),
    ("06-rice", "a young prince picks white rice grains one by one from a woven basket"),
    ("07-banh-chung", "a young prince kneeling beside a square bundle shaped like a wrapped gift box, wrapped in leaves, tied with four bamboo strings, rice paddies behind him"),
    ("08-banh-giay", "a young prince kneeling beside a plate of flat round white mochi discs, pressed thin and flat like large coins"),
    ("09-offerings", "a palace courtyard heaped with fish, game and treasures, and one small low table with simple offerings"),
    ("10-judgment", "an old king tastes an offering while a young prince kneels and explains, princes watching"),
]
SEED, SIZE, STEPS = 7, "1024x1024", 20


def parse_created_at(value: str) -> datetime:
    """ISO timestamp, or HH:MM[:SS] local time today."""
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        parts = [int(p) for p in value.split(":")]
        h, m, s = (parts + [0])[:3]
        dt = datetime.now().replace(hour=h, minute=m, second=s, microsecond=0)
    return dt.astimezone()  # naive -> local time zone


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--price-per-hour", type=float, required=True, help="the USD/h your run paid (preemptible price at run time)")
    ap.add_argument("--price-source", required=True, help="where the price came from and when")
    ap.add_argument("--gpu", required=True, help="as shown on the Endpoint, e.g. L40S")
    ap.add_argument("--region", required=True, help="as shown on the Endpoint, e.g. eu-north1")
    ap.add_argument("--mode", default="endpoint", choices=["endpoint", "local"], help="local is the free dry run")
    ap.add_argument("--out", default=None)
    ap.add_argument("--created-at", default=None,
                    help="when you clicked Create (HH:MM:SS local, or ISO); required for --mode endpoint")
    args = ap.parse_args()
    if args.mode == "endpoint" and not args.created_at:
        ap.error("--created-at is required for an Endpoint run: billing starts at Create")

    t_launch = time.monotonic()
    created = parse_created_at(args.created_at) if args.created_at else datetime.now().astimezone()
    since_create_s = (datetime.now().astimezone() - created).total_seconds()
    if since_create_s < 0 or since_create_s > 3600:
        sys.exit(f"--created-at is {since_create_s:.0f}s ago; check the time you typed")

    base, token = setup_endpoint(ENV_FILE)
    if args.mode == "endpoint" and not base.startswith("https://"):
        sys.exit(f"{ENV_FILE} has BASE_URL={base}, not the Endpoint's https:// URL")
    wait_ready(base, token, deadline_s=900)
    ready_s = since_create_s + time.monotonic() - t_launch
    print(f"ready {ready_s:.1f}s after Create (startup + model load)", flush=True)

    out = Path(args.out or f"runs/{args.mode}-{time.strftime('%Y%m%dT%H%M%S')}")
    out.mkdir(parents=True, exist_ok=False)
    latencies, assets, status = [], [], "running"
    try:
        for name, scene in PAGES:
            body = {"model": MODEL, "prompt": f"{scene}. {STYLE}", "negative_prompt": NEG, "size": SIZE,
                    "seed": SEED, "num_inference_steps": STEPS, "response_format": "b64_json"}
            t = time.monotonic()
            r = requests.post(f"{base}/v1/images/generations", headers={"Authorization": f"Bearer {token}"},
                              json=body, timeout=300, verify=certifi.where())
            if not r.ok:
                raise RuntimeError(f"{name}: HTTP {r.status_code} {r.text[:300]}")
            png = base64.b64decode(r.json()["data"][0]["b64_json"])
            latencies.append(round(time.monotonic() - t, 4))
            path = out / f"{name}.png"
            path.write_bytes(png)
            assets.append(asset_record(path))
            print(f"{name}: {latencies[-1]:.2f}s", flush=True)
        status = "ok"
    except BaseException as exc:
        status = f"failed: {exc!r}"[:500]
        raise
    finally:
        print("\n>>> STOP THE ENDPOINT NOW (if this was a Nebius run) <<<\n", flush=True)
        write_json(out / "metrics.json", {
            "status": status, "mode": args.mode, "gpu": args.gpu, "region": args.region,
            "created_at": created.isoformat(), "price_per_hour": args.price_per_hour,
            "price_source": args.price_source, "model": MODEL, "seed": SEED, "size": SIZE, "steps": STEPS,
            "style": STYLE, "negative_prompt": NEG, "pages": dict(PAGES),
            "startup_plus_load_s": round(ready_s, 2), "latency_s": latencies, "assets": assets,
        })

    cost = calculate_cost(ready_s, 0.0, latencies, args.price_per_hour, counts=(1, 10, 100, 1000))
    cost |= {"price_per_hour": args.price_per_hour, "median_gen_s": statistics.median(latencies)}
    write_json(out / "cost.json", cost)
    print(json.dumps(cost, indent=2))

    t = 256
    sheet = Image.new("RGB", (t * 5, (t + 18) * 2), "white")
    d = ImageDraw.Draw(sheet)
    for i, (name, _) in enumerate(PAGES):
        x, y = (i % 5) * t, (i // 5) * (t + 18)
        sheet.paste(Image.open(out / f"{name}.png").convert("RGB").resize((t, t)), (x, y + 18))
        d.text((x + 4, y + 3), name, fill="black")
    sheet.save(out / "sheet.png")
    print(out.resolve())


if __name__ == "__main__":
    main()
