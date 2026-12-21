"""Free stand-in for the Module 1 Job worker: `--step text --step illustration` on local-sana.

    python hw3/local_worker.py --kids shard.csv --out runs/local-bucket/<prefix>/<label> [--pause-after 5]

It writes the same files as `batch_inference.py` in the Job: cards/<id>/card.json,
cards/<id>/illustration.png and, only when the whole shard is done, metrics_batch.json with
steps.illustration.latency_s keyed by order ID. Sana settings match the worker's
(1600M, 512x512, 20 steps, guidance 4.5, seed 7). --pause-after mimics pause_worker.py:
it stops after that many saved pictures and waits to be killed.
"""

import argparse
import base64
import json
import os
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from orders import load_orders

SANA = os.getenv("LOCAL_SANA", "http://127.0.0.1:8000")
PARAMS = {"size": "512x512", "num_inference_steps": 20, "guidance_scale": 4.5, "seed": 7}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def draw(prompt: str) -> bytes:
    response = requests.post(
        f"{SANA}/v1/images/generations",
        json={"prompt": prompt, "response_format": "b64_json", **PARAMS},
        timeout=300,
    )
    response.raise_for_status()
    return base64.b64decode(response.json()["data"][0]["b64_json"])


def save_once(data: bytes, out: Path) -> None:
    """Write locally first, then copy once, as the worker does for a bucket mount."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=out.suffix) as tmp:
        tmp.write(data)
    shutil.copyfile(tmp.name, out)
    os.unlink(tmp.name)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--kids", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pause-after", type=int, default=0)
    args = parser.parse_args()

    kids = load_orders(args.kids)
    started, t0 = now(), time.monotonic()
    latency = {}
    for number, kid in enumerate(kids, start=1):
        folder = args.out / "cards" / kid["id"]
        folder.mkdir(parents=True, exist_ok=True)
        card = {
            "kid": kid,
            "gifts": [kid["wishlist"]],
            "wish": kid["wish"],
            "mood": "warm",
            "greeting": kid["greeting"],
            "image_prompt": kid["prompt"],
        }
        (folder / "card.json").write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
        t = time.monotonic()
        png = draw(kid["prompt"])
        latency[kid["id"]] = round(time.monotonic() - t, 3)
        save_once(png, folder / "illustration.png")
        print(f"{time.strftime('%H:%M:%S')} illustration {number}/{len(kids)} {kid['id']}", flush=True)
        if number == args.pause_after:
            print("Paused for the demo. Kill this worker.", flush=True)
            while True:
                time.sleep(60)

    metrics = {
        "n": len(kids),
        "kids_csv": str(args.kids),
        "gpu": "local RTX 5070 Ti (local-sana)",
        "started_at": started,
        "finished_at": now(),
        "runtime_s": round(time.monotonic() - t0, 3),
        "steps": {"text": {"latency_s": {}}, "illustration": {"latency_s": latency}},
    }
    (args.out / "metrics_batch.json").write_text(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
