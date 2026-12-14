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

## My own idea: Tết Tales, page 8

[tet-tales-agent.ipynb](tet-tales-agent.ipynb) runs the same loop on my picture book *Bánh Chưng Bánh Giầy*: prince Lang Liêu with a plate of bánh giầy, which must be **flat** white rice discs, in Đông Sơn bronze-drum line art. Keyframes come from Sana on my local GPU (4 images in 9 s, free). The judge is GLM-5.3-Flash with my own brief. The tool code adds the style and negative prompt, so the agent only writes the scene.

![The four options: 0 PASS, 1 to 3 RETRY](tet-tales-options.png)

- **Caught:** the rice mound in option 1, the brown ink in option 2, and the ball on a stick in option 3: none of them is a flat disc.
- **Missed:** option 0 passed, but its discs have dark centres and don't read as white.
- **Got wrong:** it called the tall feathered headdress in option 3 Chinese or Japanese clothing. That headdress is the Đông Sơn drum motif, and option 0, which passed, has the same one. A judge only knows the culture the brief explains: the brief should say what Đông Sơn figures wear.
