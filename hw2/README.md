# Homework 2: Media Agent

Module 2 of [Production AI Agents for Generative Media](https://github.com/DataTalksClub/production-ai-agents-for-media-generation): an agent that starts its own GPU, and a judge that checks each keyframe against a brief before a video can start.

| Notebook | What ran | Cost |
|---|---|---|
| [03-gpu-tools-local.ipynb](03-gpu-tools-local.ipynb) | Lesson 2.3 with Leo's birthday-card idea, as a **free dry run**: the Endpoint and the Job are a local Sana server on an RTX 5070 Ti. The agents, tools and instructions are the course's | $0 GPU |
| [03-gpu-tools.ipynb](03-gpu-tools.ipynb) | The same Job agent on **Nebius**: one spot H100 Job made the 4 keyframe options (the 6-prompt call was refused by `MAX_OPTIONS = 4`). The Endpoint part was skipped: the dry run already showed its tool calls | 212 s, about $0.12, so **$0.03 per image** |
| [04-judge-loop.ipynb](04-judge-loop.ipynb) | Lesson 2.4: the image judge on the three test images, the homework's brief changes and 5x consistency run, and the review-and-retry loop with one keyframe batch | Token Factory tokens only |

Of the Job's 212 s, Sana's load was 52 s and the four images about 8 s; the rest was starting the VM and pulling the image. One Job for several options pays that fixed cost once.

The judge (GLM-5.3-Flash on Nebius Token Factory) matched the reference verdict 15 times out of 15. With "readable text or letters" taken out of the brief, it passed the image with a signature in the corner: a judge only checks what the brief says.

`make_notebooks.py` makes these notebooks from the course's, with the homework edits. `gpu_utils.py` has one change: without the `aws` CLI, bucket copies use boto3. Settings go in `.env` (see `.env.example`), never in the repo.
