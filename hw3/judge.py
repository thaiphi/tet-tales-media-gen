"""The HW3 picture judge: lesson 3.3's Gemma 3 27B reviewer with my Tết Tales brief.

`review_file` judges a local PNG (dry run). For the Nebius run, `batch_costs.review_picture`
takes the same `brief(order)`.
"""

import hashlib
import json
from pathlib import Path

from module2 import INSTRUCTIONS, VISION_MODEL, LLMPrice, live_judge, review_once

# Gemma 3 27B on Token Factory, USD per million tokens (lesson 3.3's recorded price).
JUDGE_PRICE = LLMPrice(input_per_m=0.10, output_per_m=0.30)


def brief(order: dict[str, str]) -> str:
    """The homework's brief, plus what my style looks like so the judge doesn't fail it."""
    return (
        f"Storybook scene: {order['prompt']}\n"
        f"Must show: a child using at least one of these gifts: {order['wishlist']}.\n"
        "Must not show: lettering or logos.\n"
        "Style note: black line art on cream with birds, blossoms and circular borders is the intended "
        "look, not a problem: judge the child and the gift, not how closely the style matches."
    )


async def review_file(judge, order: dict[str, str], png: Path, cache: Path) -> dict:
    """Review one local PNG once; the cache key covers the image, brief, model and instructions."""
    data = png.read_bytes()
    text = brief(order)
    identity = hashlib.sha256(data + text.encode() + VISION_MODEL.encode() + INSTRUCTIONS.encode()).hexdigest()
    result_file = cache / order["id"] / f"{identity}.json"
    if result_file.exists():
        return json.loads(result_file.read_text())
    verdict = await review_once(judge, text, data, cache / order["id"] / f"{identity}.jsonl")
    result = {"id": order["id"], **verdict}
    result_file.parent.mkdir(parents=True, exist_ok=True)
    result_file.write_text(json.dumps(result, indent=2))
    return result


__all__ = ["JUDGE_PRICE", "brief", "live_judge", "review_file"]
