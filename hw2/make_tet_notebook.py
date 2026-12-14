"""Build tet-tales-agent.ipynb: the 2.4 review-and-retry loop on my own idea (Learning in Public).

    python make_tet_notebook.py [--force]

Page 8 of "Bánh Chưng Bánh Giầy": the prince with a plate of flat bánh giầy, in Đông Sơn
bronze-drum line art. Keyframes come from local-sana (free); the judge is the 2.2 model on Token
Factory with my brief. No video tool: Wan isn't running locally.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "tet-tales-agent.ipynb"

CELLS = [
    ("markdown", """# Tết Tales: the media agent and judge on my own idea

Homework 2's Learning in Public part: the 2.4 loop (keyframe options, a judge with a brief, one retry batch) on page 8 of my picture book *Bánh Chưng Bánh Giầy*. Prince Lang Liêu offers the king round rice cakes, bánh giầy, which are **flat white discs**, not balls or birthday cakes.

- Keyframes: Sana on my local RTX 5070 Ti (`local-sana`), free. The agent writes the scene; the tool code adds the HW1 Đông Sơn style and negative prompt, so the agent can't change the look.
- Judge: `GLM-5.3-Flash` on Nebius Token Factory (the 2.2 model, no fallback) with my brief.
- At most 2 batches of up to 4 options. No video tool here."""),
    ("code", """import asyncio
import base64
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal

import dotenv
import requests
from pydantic import BaseModel, model_validator
from pydantic_ai import Agent, BinaryContent, ModelRetry, RunContext

CODE = Path.cwd()
sys.path.insert(0, str(CODE))
dotenv.load_dotenv(CODE / ".env", override=True)

from agent_utils import MODEL_NAME, NamedCallback, lesson_model, show_gallery, token_factory_model

LOCAL_SANA = "http://127.0.0.1:8000"
SANA_MODEL = "Efficient-Large-Model/Sana_1600M_1024px_diffusers"
requests.get(f"{LOCAL_SANA}/v1/models", timeout=10).raise_for_status()"""),
    ("markdown", "## The brief\n\nWhat the page must show and must not, each item something you can check in one image. The \"must not\" list comes from what went wrong in my style tests: Sana draws Western birthday cakes for \"cake\", adds bows, and turns a \"grid\" into comic panels."),
    ("code", '''brief = """
Idea: page 8 of the Vietnamese legend "Banh Chung Banh Giay": the young prince Lang Lieu kneels
beside a plate of banh giay, round white rice cakes, in the style of ancient Dong Son bronze drum
engravings, for a children's picture book

Must show: one young prince, a plate of round white cakes that are flat discs (not balls,
domes or stacked layers), black line art on a cream or light background
Must not show: Western birthday cakes, frosting or candles; bows or ribbons; readable text or
letters; Chinese or Japanese temples, roofs or clothing; comic panels or a grid layout
""".strip()

IMAGE_JUDGE = f"""
You review keyframes for a Vietnamese children's picture book. Compare the image with the brief:

{brief}

PASS only if everything in "Must show" is clearly visible and nothing
from "Must not show" is in the image. Otherwise RETRY: list the problems
and say how to change the image prompt to fix them.
""".strip()


class Review(BaseModel):
    verdict: Literal["PASS", "RETRY"]
    problems: list[str]
    fix: str

    @model_validator(mode="after")
    def retry_says_what_to_change(self):
        if self.verdict == "RETRY" and not (self.problems and self.fix.strip()):
            raise ValueError("A RETRY needs at least one problem and a fix for the prompt.")
        return self


image_judge = Agent(
    model=token_factory_model(MODEL_NAME), name="image_judge", output_type=Review, instructions=IMAGE_JUDGE
)


async def judge(image: Path, **kwargs):
    content = BinaryContent(data=image.read_bytes(), media_type="image/png")
    for attempt in range(1, 5):  # retry a failed call only; a failure isn't a verdict
        try:
            return await image_judge.run(["Review this image.", content], **kwargs)
        except Exception as exc:
            if attempt == 4:
                raise
            print(f"  judge call failed ({type(exc).__name__}), retrying")
            await asyncio.sleep(5 * attempt)'''),
    ("markdown", "## The tools\n\nSame rules as 2.4, in code: a cap on prompts and batches, one saved review per image. The style and the negative prompt are fixed here, from HW1."),
    ("code", '''STYLE = (
    "in the style of the Dong Son bronze drum tympanum engravings of ancient Vietnam: flat side-profile figures "
    "wearing tall feathered headdresses, stilt houses with boat-shaped saddle roofs, flying long-beaked Lac birds, "
    "a twelve-pointed star sun, borders of concentric circles joined by tangent lines, monochrome black line art "
    "on cream background, children's picture book"
)
NEG = (
    "pagoda, chinese architecture, japanese, curved temple roof, kimono, hanfu, photo, realistic, 3d render, shading, "
    "text, watermark, letters, native american, birthday cake, frosting, bow, ribbon, grid layout, panels, comic"
)
KEYFRAME_SIZE = "832x480"


@dataclass
class Card:
    max_options: int = 4
    max_batches: int = 2
    batches: dict[tuple, list[str]] = field(default_factory=dict)  # prompts -> image paths
    prompts: dict[str, str] = field(default_factory=dict)  # image path -> its full prompt
    reviews: dict[str, Review] = field(default_factory=dict)
    seconds: float = 0.0

    def options(self) -> list[str]:
        return [p for batch in self.batches.values() for p in batch]


def generate_keyframe_options(ctx: RunContext[Card], prompts: list[str]) -> list[str] | str:
    """
    Generate one image per scene prompt as keyframe options for the page, and return their paths.
    Describe only the scene: the art style is added for you. Then check each image with review_image.
    """
    card = ctx.deps
    if not 1 <= len(prompts) <= card.max_options:
        raise ModelRetry(f"Send between 1 and {card.max_options} prompts.")
    key = tuple(prompts)
    if key in card.batches:
        return card.batches[key]
    if len(card.batches) >= card.max_batches:
        return "Stop: no keyframe batches left. Tell the user which keyframe got PASS, or that none did."
    folder = Path("out/tet-tales") / f"batch-{len(card.batches) + 1}-{datetime.now():%H%M%S}"
    folder.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    paths = []
    for i, scene in enumerate(prompts):
        full = f"{scene}, {STYLE}"
        response = requests.post(
            f"{LOCAL_SANA}/v1/images/generations",
            json={"model": SANA_MODEL, "prompt": full, "negative_prompt": NEG, "size": KEYFRAME_SIZE,
                  "seed": 7 + i, "num_inference_steps": 20, "response_format": "b64_json"},
            timeout=600,
        )
        response.raise_for_status()
        path = folder / f"option-{i}.png"
        path.write_bytes(base64.b64decode(response.json()["data"][0]["b64_json"]))
        paths.append(str(path))
        card.prompts[str(path)] = scene
    card.seconds += time.monotonic() - started
    card.batches[key] = paths
    return paths


async def review_image(ctx: RunContext[Card], image: str) -> Review:
    """
    Check a keyframe option against the brief. Pass one of the paths generate_keyframe_options returned.
    Returns PASS, or RETRY with the problems and a fix for the prompt.
    """
    card = ctx.deps
    if image not in card.options():
        raise ModelRetry("Pass one of the paths generate_keyframe_options returned.")
    if image not in card.reviews:
        card.reviews[image] = (await judge(Path(image), usage=ctx.usage)).output
    return card.reviews[image]'''),
    ("markdown", "## The agent"),
    ("code", '''media_instructions = """
You make the keyframe for one page of a Vietnamese children's picture book, from the brief the user gives you.

1. Write 4 different scene prompts for the keyframe and generate them with one call
   to generate_keyframe_options. Describe the scene only: the art style is added for you.
   Never use the words "cake", "bow", "ribbon" or "grid": the image model draws birthday
   cakes, bows and comic panels for them. Say "flat round white rice discs, pressed thin
   like large coins" for the rice cakes.
2. Check every option with review_image.
3. If no option got PASS, call generate_keyframe_options once more, with prompts
   changed by the reviews' fix, and check the new options with review_image.
4. Tell the user which keyframe passed, or why none did.
""".strip()

media_agent = Agent(
    name="media_agent",
    model=lesson_model(),
    deps_type=Card,
    tools=[generate_keyframe_options, review_image],
    instructions=media_instructions,
)'''),
    ("code", '''card = Card()
result = await media_agent.run(brief, deps=card, event_stream_handler=NamedCallback(media_agent))
print(result.output)'''),
    ("markdown", "## What the judge said\n\nEvery option with its verdict and the judge's problems. Look at each image yourself too: what did the judge catch, and what did it miss?"),
    ("code", '''for path, review in card.reviews.items():
    print(f"{path}: {review.verdict}")
    print(f"  scene: {card.prompts[path]}")
    for problem in review.problems:
        print(f"  - {problem}")
print()
print(f"{len(card.batches)} batch(es), {len(card.options())} images in {card.seconds:.0f} s on the local GPU, "
      f"{sum(r.verdict == 'PASS' for r in card.reviews.values())} PASS")
print("tokens (agent + judge):", result.usage.total_tokens)

show_gallery(
    [(p, f"{Path(p).parent.name}/{Path(p).name}: {r.verdict}\\n" + "\\n".join(r.problems)) for p, r in card.reviews.items()],
    width=320,
)'''),
]


def main() -> None:
    if OUT.exists() and "--force" not in sys.argv:
        print("kept", OUT.name, "(--force rebuilds it)")
        return
    cells = []
    for kind, text in CELLS:
        cell = {"cell_type": kind, "metadata": {}, "source": text.splitlines(keepends=True)}
        if kind == "code":
            cell |= {"execution_count": None, "outputs": []}
        cells.append(cell)
    nb = {"cells": cells, "metadata": {"kernelspec": {"name": "hw2", "display_name": "hw2", "language": "python"}},
          "nbformat": 4, "nbformat_minor": 5}
    OUT.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT.name)


if __name__ == "__main__":
    main()
