# Homework 3: Factory Scale Challenge

Module 3 of [Production AI Agents for Generative Media](https://github.com/DataTalksClub/production-ai-agents-for-media-generation): one Tết Tales illustration for each of 200 orders on Nebius Spot H100s, with one Job interrupted on purpose and a replacement that draws only the missing orders.

![All 200 pictures. Red labels got RETRY from the judge](sheet.png)

## Results ([summary.json](summary.json))

| | |
|---|---|
| Orders | 200, all with a complete PNG |
| Jobs | 5 Spot H100 Jobs (`gpu-h100-sxm`, `--preemptible --follows-spot-price`, 1 h timeout): 4 groups of 50 plus 1 replacement |
| Peak parallel Jobs | 2 (my preemptible quota) |
| Elapsed | **35.3 min** from the first submission to the last review (28.9 min to the last Job finish) |
| Cost | **$0.534**: GPU $0.518 (36.6 GPU-minutes at $0.85/h Spot) + judge $0.015 |
| Judge | 126 of 200 PASS (63%), so **$0.0042 per accepted picture** |
| Interruption | g001-050 cancelled after 5 saved pictures (k01–k05). The replacement drew the other 45 (k06–k50), **0 redrawn**, and the 5 kept fingerprints were unchanged |

Each Job spent about 3.5 min provisioning and pulling the image, about 3 min loading Sana, and under a minute drawing 50 pictures. Startup still dominates, so groups of 50 cost less than the suggested 8 groups of 25 would.

## How it ran

[factory.py](factory.py) runs the whole homework with one loop. It splits the orders into groups and keeps 2 Jobs running. The group marked for interruption runs the course's `pause_worker.py`, which stops after 5 saved pictures. The controller then cancels the Job and saves the complete PNGs with their SHA-256 in [before-resume.json](before-resume.json). Only the missing orders go to the replacement Job. After each Job, the controller reviews its pictures and checks the limits before submitting the next one. The proof of the resume comes from the replacement worker's own `metrics_batch.json` (the IDs it actually drew), compared with the saved list.

The limits were set before launch:

- **Budget $3.** Before any Job starts, the controller estimates the worst case for 5 Jobs, which came to $0.98.
- **Deadline 90 min**, counted from the first submission.
- **Minimum pass rate 50%**, applied once 25 pictures have been reviewed. The local dry run passed 56%. The floor is set a little below that so it stops on a real quality drop, not on judge noise.

None of the limits stopped the run.

## Local dry run first

The same `factory.py` ran with the `local` backend first. [local_worker.py](local_worker.py) is a stand-in for the Job worker that calls my local Sana server on an RTX 5070 Ti and writes the same files. That run tested the interruption, the replacement, the fingerprints and `summary.json` for $0.008 of judge tokens. It also tested the limits: with a 60% floor it stopped after 100 pictures at 56%.

## The orders and the judge

[make_orders.py](make_orders.py) fills in `wish`, `greeting` and `prompt` for the course's 200 rows, and checks them with the worker's `load_kids`. Each prompt shows the child using their gift on Tết morning, in Homework 1's Đông Sơn bronze-drum line art. [judge.py](judge.py) is the homework's brief, with two changes found on an 8-picture sample:

- "at least one of these gifts", because many orders list two or three gifts.
- A style note, so that the judge checks the child and the gift and not how faithful the style is.

Those changes took the sample from 3/8 to 8/8 PASS. Most of the 74 RETRY verdicts are a strict reading of the gift: a palette isn't a "paint set", and a child next to a dollhouse isn't using it. The others are pictures where Sana added orange colour or a sun disc.

## Changes to the course code

`batch_jobs.py`, `spot_resume.py`, `batch_costs.py`, `module2.py` and `pause_worker.py` are copies from Module 3, with three changes:

- `batch_jobs.cli` runs the Nebius CLI through WSL, because there is no Windows build, and turns `C:\` paths into `/mnt/c/` paths.
- `module2.py` merges two system messages into one. pydantic-ai 2.71 sends the instructions and the output schema separately, and Gemma on Token Factory rejects that with "Conversation roles must alternate".
- Keys come from `hw3/.env`, which is gitignored (see `.env.example`).
