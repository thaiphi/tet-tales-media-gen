"""Apply the Homework 2 edits to the course's 2.3 notebook and make a local-sana copy of it.

    python make_notebooks.py [--force]

Run once from hw2/. It reads the course notebook from ../../course and writes:
- 03-gpu-tools.ipynb: the Nebius version with the HW2 edits (Leo's idea, 6 prompts, and a print
  of the Job's `seconds` for Q3).
- 03-gpu-tools-local.ipynb: the same agents, tools and instructions, but the "Endpoint" is
  local-sana at http://127.0.0.1:8000 and the "Job" runs its prompts there one by one. Free
  dry run for Q1 and Q2 before the Nebius run.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COURSE_NB = HERE.parents[1] / "course/02-multi-agent-media-workflows/code/03-gpu-tools.ipynb"

LEO_IDEA = '''IDEA = (
    "Leo's birthday card. Leo, 9, wished for a red bicycle. Show the bicycle with a big bow "
    "on its handlebars, on a green lawn on a sunny morning, with balloons tied to a fence "
    "behind it, in a whimsical children's-book style. "
    "No people, no faces, no text, no logos."
)
KEYFRAME_SIZE = (832, 480)  # the video's shape (Wan2.2 in 1.4): nothing gets cropped later'''


def src(cell) -> str:
    return "".join(cell["source"])


def set_src(cell, text: str) -> None:
    cell["source"] = text.splitlines(keepends=True)
    if cell["cell_type"] == "code":
        cell["outputs"], cell["execution_count"] = [], None


def replace(cell, old: str, new: str) -> None:
    text = src(cell)
    assert text.count(old) == 1, f"expected one {old!r} in cell:\n{text[:200]}"
    set_src(cell, text.replace(old, new))


def find(cells, needle: str) -> dict:
    hits = [c for c in cells if needle in src(c)]
    assert len(hits) == 1, f"{needle!r} is in {len(hits)} cells"
    return hits[0]


def homework_edits(cells) -> None:
    """The edits Homework 2 asks for, shared by both notebooks."""
    set_src(find(cells, "IDEA = ("), LEO_IDEA)
    replace(
        find(cells, "job_instructions = "),
        "Write 4 different prompts for the idea and generate them with one call to\n"
        "generate_keyframe_options.",
        "Write 6 different prompts for the idea and generate them with one call to\n"
        "generate_keyframe_options.",
    )
    # The 2.3 agents make keyframes for a "Christmas card"; HW2 keeps the instructions as they
    # are apart from the line above, so the wording stays.


def nebius_version(nb) -> None:
    cells = nb["cells"]
    homework_edits(cells)
    tool = find(cells, "def generate_keyframe_options(")
    replace(
        tool,
        "    seconds = time.monotonic() - started  # both Jobs, if there were two: both are billed\n",
        "    seconds = time.monotonic() - started  # both Jobs, if there were two: both are billed\n"
        '    job_seconds.append(seconds)  # HW2 Q3\n'
        '    print(f"Job ran {seconds:.0f} s for {len(prompts)} prompts")\n',
    )
    replace(
        find(cells, "options = []  # (path, prompt)"),
        "options = []  # (path, prompt) of every keyframe option the Jobs made, for the gallery",
        "options = []  # (path, prompt) of every keyframe option the Jobs made, for the gallery\n"
        "job_seconds = []  # HW2 Q3: how long each generate_keyframe_options call's Job ran",
    )
    cells.insert(cells.index(find(cells, "show_gallery(options)")) + 1, hw_answers_cell())

    # Run from Windows: the nebius CLI login lives in WSL, so the library gets a token from
    # NEBIUS_IAM_TOKEN (set by the caller from `nebius iam get-access-token`) and the project here.
    setup = find(cells, "dotenv.load_dotenv(CODE")
    cells.insert(
        cells.index(setup) + 1,
        code_cell(
            "# hw2: no CLI profile on Windows. The token comes from NEBIUS_IAM_TOKEN (WSL's\n"
            "# `nebius iam get-access-token`), the project from .env, and the TLS roots from certifi\n"
            "# (the SDK's Windows path wants certifi-win32, which isn't on PyPI any more).\n"
            "import certifi\n"
            "import grpc\n"
            "import nebius_serverless as ns\n"
            "from nebius.aio.token.static import EnvBearer\n"
            "from nebius.sdk import SDK\n\n"
            'if os.environ.get("NEBIUS_IAM_TOKEN"):\n'
            "    sdk = SDK(\n"
            '        credentials=EnvBearer("NEBIUS_IAM_TOKEN"),\n'
            '        tls_credentials=grpc.ssl_channel_credentials(Path(certifi.where()).read_bytes()),\n'
            "    )\n"
            '    ns.configure(sdk=sdk, project=os.environ["NEBIUS_PROJECT_ID"], region="eu-north1")\n'
        ),
    )
    # Q1 was answered by the free local dry run (03-gpu-tools-local.ipynb): don't start an Endpoint
    skip = "# hw2: skipped to save credits. Q1 comes from the local dry run, 03-gpu-tools-local.ipynb\n"
    for needle in ("result = await media_agent.run(", "show_gallery(images)", "print(agent_endpoints())"):
        set_src(find(cells, needle), skip)
    # Clean up without the nebius CLI (WSL only): cancel this run's unfinished Jobs with the library
    set_src(
        find(cells, "delete_agent_endpoints()  # waits"),
        "# hw2: the course cell calls the nebius CLI, which is in WSL. Same check with the library;\n"
        "# `nebius ai list` in WSL confirms afterwards.\n"
        "for job in jobs:\n"
        "    cancelled = cancel_job(job)\n"
        '    print(job.id, job.status, "cancelled" if cancelled else "")\n'
        'print("Endpoints created this run:", list(endpoints))\n',
    )


def code_cell(text: str) -> dict:
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.splitlines(keepends=True)}


def hw_answers_cell() -> dict:
    return {
        "cell_type": "code",
        "metadata": {},
        "execution_count": None,
        "outputs": [],
        "source": (
            "# HW2 Q2 and Q3\n"
            'print("Q2 len(options):", len(options))\n'
            "for seconds in job_seconds:\n"
            "    job_cost = seconds / 3600 * 2.07  # H100 spot, $/h from 1.5\n"
            '    print(f"Q3 Job {seconds:.0f} s, ${job_cost:.3f}, per image ${job_cost / len(options):.4f}")\n'
        ).splitlines(keepends=True),
    }


LOCAL_ENDPOINT = '''from datetime import datetime
from typing import Literal

import requests

# LOCAL DRY RUN: the "Endpoint" is local-sana (tet-tales-media-gen/infra/local-sana), already
# running on this PC. start/stop only record the state, so the agent sees the same tools and
# answers as with Nebius, and nothing bills.
LOCAL_SANA = "http://127.0.0.1:8000"  # 127.0.0.1, not localhost: no IPv6 fallback delay
SANA_MODEL = "Efficient-Large-Model/Sana_1600M_1024px_diffusers"


class LocalEndpoint:
    url = LOCAL_SANA
    token = None
    status = "RUNNING"


class ns:  # the image tool's cell annotates `-> ns.Endpoint`
    Endpoint = LocalEndpoint


endpoints = {}  # model -> LocalEndpoint
running_since = {}  # model -> when it last "started"


def start_endpoint(model: Literal["sana"]) -> str:
    """
    Start a GPU endpoint for the model and wait until it's ready.
    sana generates images. It takes several minutes. A running endpoint is reused.
    """
    endpoints.setdefault(model, LocalEndpoint())
    running_since.setdefault(model, time.monotonic())
    requests.get(f"{LOCAL_SANA}/v1/models", timeout=10).raise_for_status()
    return f"The {model} endpoint is ready"
'''

LOCAL_STOP = '''def stop_endpoint(model: Literal["sana"]) -> str:
    """
    Stop the GPU endpoint for the model. Call it as soon as you don't need that model.
    start_endpoint starts it again.
    """
    if model not in running_since:
        return f"The {model} endpoint isn't running"
    del running_since[model]  # local-sana keeps running: it's free
    return f"The {model} endpoint is stopped"


def stop_endpoints() -> None:
    for model in list(running_since):
        stop_endpoint(model)
'''

LOCAL_JOB_SETUP = '''import base64
import json
import sys

options = []  # (path, prompt) of every keyframe option the "Jobs" made, for the gallery
job_seconds = []  # how long each generate_keyframe_options call took
SEED = 7  # job_gen.py: SANA's seed + i per image
'''

LOCAL_JOB_TOOL = '''MAX_OPTIONS = 4


def generate_keyframe_options(prompts: list[str]) -> list[str]:
    """
    Generate one image per prompt with sana, all in one GPU Job, and return their paths.
    Send 2 to 4 different prompts for the same idea.
    The Job starts a GPU, loads the model once, makes the images and stops by itself.
    It takes several minutes.
    """
    if not 1 <= len(prompts) <= MAX_OPTIONS:
        raise ModelRetry(f"Send between 1 and {MAX_OPTIONS} prompts.")

    # LOCAL DRY RUN: local-sana stands in for the Job: same prompts, size and per-image seed
    name = f"images-{datetime.now():%Y%m%d-%H%M%S}"
    local = Path("out/jobs-local") / name
    local.mkdir(parents=True, exist_ok=True)
    width, height = KEYFRAME_SIZE
    started = time.monotonic()
    paths = []
    for i, prompt in enumerate(prompts):
        response = requests.post(
            f"{LOCAL_SANA}/v1/images/generations",
            json={
                "model": SANA_MODEL,
                "prompt": prompt,
                "size": f"{width}x{height}",
                "seed": SEED + i,
                "num_inference_steps": 20,
                "response_format": "b64_json",
            },
            timeout=600,
        )
        response.raise_for_status()
        path = local / f"image-{i}.png"
        path.write_bytes(base64.b64decode(response.json()["data"][0]["b64_json"]))
        paths.append(str(path))
    seconds = time.monotonic() - started
    job_seconds.append(seconds)
    print(f"local 'Job' ran {seconds:.0f} s for {len(prompts)} prompts")
    options.extend(zip(paths, prompts, strict=True))
    return paths
'''


def local_version(nb) -> None:
    cells = nb["cells"]
    homework_edits(cells)
    set_src(find(cells, "def start_endpoint("), LOCAL_ENDPOINT)
    set_src(find(cells, "def stop_endpoint("), LOCAL_STOP)
    set_src(find(cells, "print(agent_endpoints())"), "print(running_since)  # empty: stopped")
    set_src(find(cells, "WORKER_IMAGE = "), LOCAL_JOB_SETUP)
    set_src(find(cells, "def generate_keyframe_options("), LOCAL_JOB_TOOL)
    set_src(find(cells, "def cancel_job("), "# LOCAL DRY RUN: no Nebius Job to cancel")
    replace(
        find(cells, "result = await job_agent.run("),
        "try:\n    result = await job_agent.run(IDEA, event_stream_handler=NamedCallback(job_agent))\n"
        "finally:\n    for job in jobs:\n        cancel_job(job)  # whatever happens to the agent, no Job of this run keeps running\n",
        "result = await job_agent.run(IDEA, event_stream_handler=NamedCallback(job_agent))\n",
    )
    set_src(find(cells, "delete_agent_endpoints()  # waits"), "# LOCAL DRY RUN: nothing on Nebius to clean up")
    cells.insert(cells.index(find(cells, "show_gallery(options)")) + 1, hw_answers_cell())
    cells.insert(
        0,
        {
            "cell_type": "markdown",
            "metadata": {},
            "source": [
                "> **Local dry run** of the 2.3 notebook for Homework 2: the Endpoint and the Job are "
                "local-sana on this PC, so nothing bills on Nebius. The agents, tool signatures, "
                "docstrings and instructions are the course's. Q3's cost needs the real Job: see "
                "`03-gpu-tools.ipynb`."
            ],
        },
    )


JUDGE_CELLS = [
    ("markdown", "## Homework 2: Q4 to Q6\n\nThe judge is pinned to `MODEL_NAME` (the 2.2 model) for all three questions, "
     "and every brief change rebuilds `IMAGE_JUDGE` and `image_judge`, as the homework asks."),
    ("code", '''async def judge_retrying(agent, image, tries=4):
    """judge(), retried only on a failed call (e.g. "System is overloaded"): a failure isn't a verdict."""
    for attempt in range(1, tries + 1):
        try:
            return await judge(agent, image)
        except Exception as exc:
            if attempt == tries:
                raise
            print(f"  call failed ({type(exc).__name__}: {str(exc)[:80]}), retrying")
            await asyncio.sleep(5 * attempt)


def set_brief(must_not_show: str):
    """Rebuild the brief, IMAGE_JUDGE and the judge, like running the cells from the brief down."""
    global brief, IMAGE_JUDGE, image_judge
    brief = f"""
Idea: Emma's Christmas card. Emma, 7, wished for a telescope: the telescope on snow under
a starry night sky, with a small decorated Christmas tree and wrapped presents,
in a whimsical children's-book style

Must show: the telescope, snow on the ground, the night sky with stars
Must not show: {must_not_show}

""".strip()
    IMAGE_JUDGE = f"""
You review keyframes for an animated Christmas card. Compare the image with the brief:

{brief}

PASS only if everything in "Must show" is clearly visible and nothing
from "Must not show" is in the image. Otherwise RETRY: list the problems
and say how to change the image prompt to fix them.
""".strip()
    image_judge = image_judge_for(token_factory_model(MODEL_NAME))
    print(brief.splitlines()[-1])'''),
    ("markdown", "### Q4. Judging with a shorter brief"),
    ("code", '''set_brief("people or faces")
q4 = {}
for name in CASES:
    review = (await judge_retrying(image_judge, FIXTURES / name)).output
    q4[name] = review.verdict
    print(f"{name:<28} reference {CASES[name]:<6} judge {review.verdict:<6} {review.problems}")
print("Q4 PASS count:", sum(v == "PASS" for v in q4.values()), "of", len(q4))'''),
    ("markdown", "### Q5. Judge consistency: the full brief, 5 runs per image"),
    ("code", '''set_brief("people or faces, readable text or letters, logos or brand names")
matches = 0
q5 = {name: [] for name in CASES}
for name, expected in CASES.items():
    for _ in range(5):
        result = await judge_retrying(image_judge, FIXTURES / name)
        q5[name].append(result.output.verdict)
        matches += result.output.verdict == expected
for name, verdicts in q5.items():
    print(f"{name:<28} reference {CASES[name]:<6} {verdicts}")
print("Q5 matches:", matches, "of 15")'''),
    ("markdown", "### Q6. Reviews with one batch\n\nSame full brief and `MODEL_NAME` judge as Q5."),
    ("code", '''card = Card(max_batches=1)
result = await media_agent.run(brief, deps=card, event_stream_handler=NamedCallback(media_agent))
print(result.output)
print()
print("Q6 len(card.reviews):", len(card.reviews))
for name, review in card.reviews.items():
    print(f"  {name}: {review.verdict} {review.problems}")
print("card.clips:", card.clips)'''),
]


def judge_version(nb) -> None:
    for kind, text in JUDGE_CELLS:
        cell = {"cell_type": kind, "metadata": {}, "source": text.splitlines(keepends=True)}
        if kind == "code":
            cell |= {"execution_count": None, "outputs": []}
        nb["cells"].append(cell)


def main() -> None:
    course_04 = COURSE_NB.with_name("04-judge-loop.ipynb")
    for out, src_nb, edit in (
        ("03-gpu-tools.ipynb", COURSE_NB, nebius_version),
        ("03-gpu-tools-local.ipynb", COURSE_NB, local_version),
        ("04-judge-loop.ipynb", course_04, judge_version),
    ):
        if (HERE / out).exists() and "--force" not in sys.argv:
            print("kept", out, "(it may hold run outputs; --force rebuilds it)")
            continue
        nb = json.loads(src_nb.read_text(encoding="utf-8"))
        edit(nb)
        (HERE / out).write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("wrote", out)


if __name__ == "__main__":
    main()
