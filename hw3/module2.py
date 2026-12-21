"""Use lesson 2.4's image review in a batch, keeping one usage receipt per attempt."""

import json
import os
import sys
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, model_validator
from pydantic_ai import Agent, BinaryContent, PromptedOutput, RunUsage, UnexpectedModelBehavior

# HW3 copy: agent_utils comes from this repo's hw2/; the judge key from hw3/.env.
MODULE2_CODE = Path(__file__).resolve().parents[1] / "hw2"
HW3_ENV = Path(__file__).resolve().parent / ".env"  # judge key for HW3
sys.path.insert(0, str(MODULE2_CODE))
from agent_utils import token_factory_model  # noqa: E402

TRACES = Path(__file__).resolve().parent / "runs" / "judge"
VISION_MODEL = "google/gemma-3-27b-it"
INSTRUCTIONS = (
    "Review the illustration against the supplied brief. PASS only if everything "
    "under Must show is clearly visible and nothing under Must not show appears. "
    "Otherwise RETRY, list the problems and suggest a fix for the prompt."
)


class Review(BaseModel):
    """The Review from lesson 2.4, where it is defined in the notebook."""

    verdict: Literal["PASS", "RETRY"]
    problems: list[str]
    fix: str

    @model_validator(mode="after")
    def retry_says_what_to_change(self):
        if self.verdict == "RETRY" and not (self.problems and self.fix.strip()):
            raise ValueError("A RETRY needs at least one problem and a fix for the prompt.")
        return self


class LLMPrice(BaseModel):
    input_per_m: float
    output_per_m: float

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.input_per_m + tokens_out * self.output_per_m) / 1e6


def judge_model():
    key = dotenv_values(HW3_ENV).get("NEBIUS_API_KEY")
    if key:
        os.environ["NEBIUS_API_KEY"] = key
    elif not os.getenv("NEBIUS_API_KEY"):
        raise ValueError("Set NEBIUS_API_KEY in Module 2 code/.env or in your environment.")
    return token_factory_model(VISION_MODEL)


async def check_judge_account() -> None:
    models = await judge_model().client.models.list()
    if VISION_MODEL not in {model.id for model in models.data}:
        raise ValueError(f"{VISION_MODEL} is unavailable on this account.")
    source = (
        "hw3/.env"
        if dotenv_values(HW3_ENV).get("NEBIUS_API_KEY")
        else "kernel environment"
    )
    print(f"Token Factory model access verified: {VISION_MODEL} (key from {source})")


def merge_system_messages(model) -> None:
    """HW3 patch: pydantic-ai 2.71 sends the instructions and the PromptedOutput schema as two
    system messages, and Gemma's chat template on Token Factory answers 400 ("Conversation roles
    must alternate"). Join consecutive system messages into one before the request goes out."""
    completions = model.client.chat.completions
    create = completions.create

    async def merged(*args, **kwargs):
        messages = []
        for message in kwargs["messages"]:
            if messages and message["role"] == "system" == messages[-1]["role"]:
                messages[-1] = {**messages[-1], "content": f"{messages[-1]['content']}\n\n{message['content']}"}
            else:
                messages.append(message)
        kwargs["messages"] = messages
        return await create(*args, **kwargs)

    completions.create = merged


def live_judge() -> Agent:
    # Gemma takes a JSON schema through response_format rather than a tool call.
    response_format = {
        "type": "json_schema",
        "json_schema": {"name": "review", "schema": Review.model_json_schema()},
    }
    model = judge_model()
    merge_system_messages(model)
    return Agent(
        model,
        output_type=PromptedOutput(Review),
        instructions=INSTRUCTIONS,
        model_settings={"temperature": 0, "extra_body": {"response_format": response_format}},
    )


def receipts(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


async def review_once(judge: Agent, brief: str, data: bytes, path: Path) -> dict:
    """Recover a finished verdict and include token use from earlier interrupted attempts."""
    previous = receipts(path)
    if previous and previous[-1]["review"] is not None:
        return previous[-1]["review"]
    usage = RunUsage()
    result = None
    try:
        try:
            run = await judge.run(
                [brief, BinaryContent(data=data, media_type="image/png")], usage=usage
            )
            result = {
                "verdict": run.output.verdict,
                "reasons": run.output.problems,
                "fix": run.output.fix,
            }
        except UnexpectedModelBehavior as exc:
            result = {"verdict": "UNPARSEABLE", "reasons": [str(exc)]}
        result["tokens_in"] = usage.input_tokens + sum(r["tokens_in"] for r in previous)
        result["tokens_out"] = usage.output_tokens + sum(r["tokens_out"] for r in previous)
        return result
    finally:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as out:
            print(
                json.dumps(
                    {
                        "tokens_in": usage.input_tokens,
                        "tokens_out": usage.output_tokens,
                        "review": result,
                    }
                ),
                file=out,
            )
