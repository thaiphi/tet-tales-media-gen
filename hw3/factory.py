"""Homework 3 controller: 200 Tết Tales orders, groups on parallel slots, one interruption and
its replacement, a judge review of every saved picture, run limits and one summary.json.

    python factory.py local  --run dry-01                      # free: local-sana stand-in worker
    python factory.py nebius --run hw3-01 --bucket <name>      # Spot H100 Jobs (asks for nothing: check the plan first)

The same loop drives both backends. A group of orders is one Job. The group marked for
interruption runs pause_worker (it stops after PAUSE_AFTER saved pictures); the controller
cancels it, fingerprints the complete PNGs, and queues a replacement Job with only the
missing orders. After each Job, its pictures are reviewed and the limits are checked before
the next submission.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from judge import JUDGE_PRICE, brief, live_judge, review_file
from orders import HERE, complete_png, load_orders, sha256, split, write_orders

TERMINAL = {"COMPLETED", "CANCELLED", "CANCELED", "FAILED", "ERROR", "DELETING"}


@dataclass
class Limits:
    budget_usd: float
    deadline_min: float
    min_acceptance: float
    min_reviews: int = 25  # judge the floor only once a full group has been reviewed


@dataclass
class Plan:
    group_size: int = 50
    parallel: int = 2
    interrupt_group: int = 0  # index of the group that is interrupted
    pause_after: int = 5
    spot_usd_per_hour: float = 0.85
    est_job_min: float = 9.0  # startup + load + drawing, from lesson 3.3's 25-order Job


def now() -> datetime:
    return datetime.now(UTC)


# --- backends -------------------------------------------------------------------------------


class LocalBackend:
    """Jobs are local_worker.py processes on local-sana; the bucket is a local folder."""

    rate = 0.0

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.root = HERE / "runs" / "local-bucket" / "runs" / "03-batch-media-generation-at-scale" / run_id
        self.folder = HERE / "runs" / "local" / run_id
        self.folder.mkdir(parents=True, exist_ok=True)
        self.procs: dict[str, subprocess.Popen] = {}
        self.times: dict[str, dict[str, str | None]] = {}
        self.cancelled: set[str] = set()

    def submit(self, label: str, rows: list[dict], pause_after: int | None) -> str:
        shard = self.folder / f"{label}.csv"
        write_orders(shard, rows)
        command = [sys.executable, str(HERE / "local_worker.py"), "--kids", str(shard), "--out", str(self.root / label)]
        if pause_after:
            command += ["--pause-after", str(pause_after)]
        log = (self.folder / f"{label}.log").open("w")
        job_id = f"local-{label}"
        self.procs[job_id] = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        self.times[job_id] = {"created": now().isoformat(), "finished": None}
        return job_id

    def state(self, job_id: str) -> str:
        code = self.procs[job_id].poll()
        if code is None:
            return "RUNNING"
        if self.times[job_id]["finished"] is None:
            self.times[job_id]["finished"] = now().isoformat()
        if job_id in self.cancelled:
            return "CANCELLED"
        return "COMPLETED" if code == 0 else "FAILED"

    def cancel(self, job_id: str) -> str:
        self.cancelled.add(job_id)
        self.procs[job_id].kill()
        self.procs[job_id].wait()
        return self.state(job_id)

    def read(self, label: str, order_id: str) -> bytes | None:
        path = self.root / label / "cards" / order_id / "illustration.png"
        return path.read_bytes() if path.exists() else None

    def picture_ids(self, label: str) -> list[str]:
        return [p.parent.name for p in (self.root / label / "cards").glob("*/illustration.png")]

    def metrics(self, label: str) -> dict | None:
        path = self.root / label / "metrics_batch.json"
        return json.loads(path.read_text()) if path.exists() else None

    def window(self, job_id: str, label: str) -> tuple[datetime, datetime | None]:
        t = self.times[job_id]
        return datetime.fromisoformat(t["created"]), (datetime.fromisoformat(t["finished"]) if t["finished"] else None)

    def save_json(self, name: str, value: dict) -> None:
        data = json.dumps(value, indent=2, sort_keys=True)
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(data)
        (self.folder / name).write_text(data)

    def load_json(self, name: str) -> dict | None:
        path = self.root / name
        return json.loads(path.read_text()) if path.exists() else None

    async def review(self, judge, label: str, job_id: str, order: dict) -> dict:
        png = self.root / label / "cards" / order["id"] / "illustration.png"
        if not png.exists():
            return {"id": order["id"], "verdict": "MISSING", "tokens_in": 0, "tokens_out": 0}
        return await review_file(judge, order, png, self.folder / "reviews" / label)


class NebiusBackend:
    """Spot H100 Jobs running the course worker image; pictures in the course bucket."""

    def __init__(self, run_id: str, bucket: str, rate: float) -> None:
        import os

        from dotenv import dotenv_values

        from batch_jobs import SpotBatch

        # Object Storage keys for boto3 come from hw3/.env (gitignored).
        for key, value in dotenv_values(HERE / ".env").items():
            if key.startswith("AWS_") and value and not os.getenv(key):
                os.environ[key] = value

        self.rate = rate
        self.batch = SpotBatch(bucket, run_id=run_id)
        self.batch.show_account()
        self.folder = self.batch.folder
        self.labels: dict[str, str] = {}

    def submit(self, label: str, rows: list[dict], pause_after: int | None) -> str:
        from spot_resume import submit_pausing_worker

        if pause_after:
            job_id = submit_pausing_worker(self.batch, label, rows, pause_after)
        else:
            job_id = self.batch.submit(label, rows)
        self.labels[job_id] = label
        return job_id

    def state(self, job_id: str) -> str:
        from spot_resume import job_info

        return job_info(job_id)["status"]["state"]

    def cancel(self, job_id: str) -> str:
        from spot_resume import cancel_and_wait

        return cancel_and_wait(job_id, self.labels.get(job_id, job_id))

    def read(self, label: str, order_id: str) -> bytes | None:
        from batch_jobs import read_object

        return read_object(self.batch.s3, self.batch.bucket, f"{self.batch.prefix}/{label}/cards/{order_id}/illustration.png")

    def picture_ids(self, label: str) -> list[str]:
        from spot_resume import picture_keys

        return [key.split("/")[-2] for key in picture_keys(self.batch, label)]

    def metrics(self, label: str) -> dict | None:
        from batch_jobs import read_object

        raw = read_object(self.batch.s3, self.batch.bucket, f"{self.batch.prefix}/{label}/metrics_batch.json")
        return json.loads(raw) if raw is not None else None

    def window(self, job_id: str, label: str) -> tuple[datetime, datetime | None]:
        from spot_resume import finished_time, job_info

        job = job_info(job_id)
        created = datetime.fromisoformat(job["metadata"]["created_at"])
        if job["status"]["state"] not in TERMINAL:
            return created, None
        fallback = "before-resume.json" if self.load_json("before-resume.json") else None
        try:
            return created, finished_time(self.batch, label, job, fallback_key=fallback)
        except ValueError:
            return created, now()  # upper bound: first time we saw it terminal

    def save_json(self, name: str, value: dict) -> None:
        from spot_resume import save_json

        save_json(self.batch, name, value)

    def load_json(self, name: str) -> dict | None:
        from batch_jobs import read_object

        raw = read_object(self.batch.s3, self.batch.bucket, f"{self.batch.prefix}/{name}")
        return json.loads(raw) if raw is not None else None

    async def review(self, judge, label: str, job_id: str, order: dict) -> dict:
        from batch_costs import review_picture

        return await review_picture(self.batch, label, job_id, order, judge, brief=brief(order))


# --- the run --------------------------------------------------------------------------------


@dataclass
class Job:
    label: str
    rows: list[dict]
    job_id: str = ""
    pause_after: int | None = None
    state: str = "QUEUED"
    reviewed: bool = False


@dataclass
class Run:
    backend: LocalBackend | NebiusBackend
    plan: Plan
    limits: Limits
    jobs: dict[str, Job] = field(default_factory=dict)
    queue: list[Job] = field(default_factory=list)
    reviews: dict[str, dict] = field(default_factory=dict)  # order id -> review
    owner: dict[str, str] = field(default_factory=dict)  # order id -> label holding its PNG
    before: dict[str, dict] = field(default_factory=dict)
    replacement: str | None = None
    first_submit: float | None = None
    first_submit_at: str | None = None
    outcome: str = ""

    def log(self, message: str) -> None:
        elapsed = f"{(time.monotonic() - self.first_submit) / 60:5.1f} min" if self.first_submit else "  --     "
        line = f"{now():%H:%M:%S} [{elapsed}] {message}"
        print(line, flush=True)
        with (self.backend.folder / "controller.log").open("a", encoding="utf-8") as out:
            out.write(line + "\n")

    # money and time
    def gpu_usd(self) -> float:
        seconds = 0.0
        for job in self.jobs.values():
            start, end = self.backend.window(job.job_id, job.label)
            seconds += ((end or now()) - start).total_seconds()
        return seconds / 3600 * self.backend.rate

    def judge_usd(self) -> float:
        tin = sum(r.get("tokens_in", 0) for r in self.reviews.values())
        tout = sum(r.get("tokens_out", 0) for r in self.reviews.values())
        return JUDGE_PRICE.cost(tin, tout)

    def elapsed_min(self) -> float:
        return (time.monotonic() - self.first_submit) / 60 if self.first_submit else 0.0

    def preflight(self, groups: int) -> None:
        jobs = groups + 1  # plus the replacement
        worst = jobs * self.plan.est_job_min / 60 * self.backend.rate * 1.5 + JUDGE_PRICE.cost(200 * 650, 200 * 120)
        self.log(f"Preflight: {jobs} Jobs, worst-case estimate ${worst:.2f} vs budget ${self.limits.budget_usd:.2f}")
        if worst > self.limits.budget_usd:
            raise SystemExit("Estimated spend is over budget: nothing submitted.")

    def limit_broken(self) -> str | None:
        if self.elapsed_min() > self.limits.deadline_min:
            return f"deadline: {self.elapsed_min():.1f} min > {self.limits.deadline_min} min"
        spend = self.gpu_usd() + self.judge_usd()
        if spend > self.limits.budget_usd:
            return f"budget: ${spend:.2f} > ${self.limits.budget_usd:.2f}"
        judged = [r for r in self.reviews.values() if r["verdict"] in {"PASS", "RETRY", "UNPARSEABLE"}]
        if len(judged) >= self.limits.min_reviews:
            rate = sum(r["verdict"] == "PASS" for r in judged) / len(judged)
            if rate < self.limits.min_acceptance:
                return f"acceptance: {rate:.0%} < {self.limits.min_acceptance:.0%} after {len(judged)} reviews"
        return None

    # steps
    def submit(self, job: Job) -> None:
        job.job_id = self.backend.submit(job.label, job.rows, job.pause_after)
        job.state = "SUBMITTED"
        if self.first_submit is None:
            self.first_submit, self.first_submit_at = time.monotonic(), now().isoformat()
        self.jobs[job.label] = job
        self.log(f"submitted {job.label} ({len(job.rows)} orders) -> {job.job_id}")

    def interrupt(self, job: Job) -> None:
        """Cancel the paused Job, keep its complete PNGs, queue the rest for a replacement."""
        state = self.backend.cancel(job.job_id)
        job.state = state
        self.log(f"cancelled {job.label}: {state}")
        saved = self.backend.load_json("before-resume.json")
        if saved is None:
            saved = {}
            for order_id in self.backend.picture_ids(job.label):
                data = self.backend.read(job.label, order_id)
                if complete_png(data):
                    saved[order_id] = {"label": job.label, "sha256": sha256(data)}
            self.backend.save_json("before-resume.json", saved)
        self.before = saved
        for order_id in saved:
            self.owner[order_id] = job.label
        remaining = [row for row in job.rows if row["id"] not in saved]
        self.log(f"{len(saved)} complete PNGs kept: {sorted(saved)}; {len(remaining)} go to the replacement")
        self.replacement = f"{job.label}-resume"
        self.queue.insert(0, Job(self.replacement, remaining))

    async def review_job(self, judge, job: Job, ids: list[str]) -> None:
        for order_id in ids:
            order = next(r for r in job.rows if r["id"] == order_id)
            self.reviews[order_id] = await self.backend.review(judge, job.label, job.job_id, order)
        verdicts = [self.reviews[i]["verdict"] for i in ids]
        self.log(f"reviewed {job.label}: {verdicts.count('PASS')}/{len(ids)} PASS")

    def completed_ids(self, job: Job) -> list[str]:
        return [row["id"] for row in job.rows if complete_png(self.backend.read(job.label, row["id"]))]

    async def go(self, orders: list[dict]) -> dict:
        groups = split(orders, self.plan.group_size)
        self.preflight(len(groups))
        for index, (label, rows) in enumerate(groups.items()):
            pause = self.plan.pause_after if index == self.plan.interrupt_group else None
            self.queue.append(Job(label, rows, pause_after=pause))
        judge = live_judge()
        stop = None
        while True:
            running = [j for j in self.jobs.values() if j.state not in TERMINAL]
            while not stop and self.queue and len(running) < self.plan.parallel:
                job = self.queue.pop(0)
                self.submit(job)
                running.append(job)
            if not running:
                break
            await asyncio.sleep(5 if isinstance(self.backend, LocalBackend) else 15)
            for job in running:
                state = self.backend.state(job.job_id)
                if state != job.state:
                    self.log(f"{job.label} {state}")
                    job.state = state
                if job.pause_after and state not in TERMINAL:
                    if len(self.backend.picture_ids(job.label)) >= job.pause_after:
                        self.interrupt(job)
                        await self.review_job(judge, job, sorted(self.before))
                elif job.pause_after and state in TERMINAL and not self.before:
                    self.interrupt(job)  # a real Spot loss arrived before the checkpoint
                    await self.review_job(judge, job, sorted(self.before))
                elif state in TERMINAL and not job.reviewed:
                    job.reviewed = True
                    ids = self.completed_ids(job)
                    for order_id in ids:
                        self.owner[order_id] = job.label
                    await self.review_job(judge, job, ids)
            stop = stop or self.limit_broken()
            if stop and not self.outcome:
                self.outcome = f"stopped by limit ({stop})"
                self.log(f"STOP: {stop}. Cancelling active Jobs, no new submissions.")
                for job in self.jobs.values():
                    if self.backend.state(job.job_id) not in TERMINAL:
                        job.state = self.backend.cancel(job.job_id)
        return self.summary(len(orders))

    def peak_parallel(self) -> int:
        events = []
        for job in self.jobs.values():
            start, end = self.backend.window(job.job_id, job.label)
            events += [(start, 1), (end or now(), -1)]
        peak = level = 0
        for _, step in sorted(events, key=lambda e: (e[0], e[1])):
            level += step
            peak = max(peak, level)
        return peak

    def summary(self, records: int) -> dict:
        drawn = set()
        if self.replacement and (metrics := self.backend.metrics(self.replacement)):
            drawn = set(metrics["steps"]["illustration"]["latency_s"])
        # Fingerprints of the kept pictures must not change during recovery.
        changed = [
            i for i, saved in self.before.items()
            if sha256(self.backend.read(saved["label"], i) or b"") != saved["sha256"]
        ]
        accepted = sum(r["verdict"] == "PASS" for r in self.reviews.values())
        reviewed = sum(r["verdict"] in {"PASS", "RETRY", "UNPARSEABLE"} for r in self.reviews.values())
        gpu, judge = self.gpu_usd(), self.judge_usd()
        report = {
            "records": records,
            "completed_records": len(self.owner),
            "outcome": self.outcome or f"finished all groups; {len(self.owner)}/{records} pictures saved",
            "job_ids": [j.job_id for j in self.jobs.values()],
            "peak_parallel_jobs": self.peak_parallel(),
            "actual_wall_min": round(self.elapsed_min(), 2),
            "total_cost_usd": round(gpu + judge, 4),
            "accepted_illustrations": accepted,
            "reviewed_illustrations": reviewed,
            "completed_before_interruption": sorted(self.before),
            "generated_on_resume": sorted(drawn),
            "regenerated_count": len(drawn & set(self.before)),
        }
        details = {
            "first_submission_at": self.first_submit_at,
            "ended_at": now().isoformat(),
            "gpu_usd": round(gpu, 4),
            "judge_usd": round(judge, 5),
            "spot_usd_per_hour": self.backend.rate,
            "limits": vars(self.limits),
            "plan": vars(self.plan),
            "fingerprints_changed": changed,
            "jobs": {
                j.label: {"job_id": j.job_id, "orders": len(j.rows), "state": j.state,
                          "window": [t.isoformat() if t else None for t in self.backend.window(j.job_id, j.label)]}
                for j in self.jobs.values()
            },
            "verdicts": {i: r["verdict"] for i, r in sorted(self.reviews.items())},
        }
        self.backend.save_json("summary.json", report)
        self.backend.save_json("run-details.json", details)
        return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("backend", choices=["local", "nebius"])
    parser.add_argument("--run", required=True)
    parser.add_argument("--bucket")
    parser.add_argument("--group-size", type=int, default=50)
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--budget", type=float, default=3.0)
    parser.add_argument("--deadline-min", type=float, default=90)
    parser.add_argument("--min-acceptance", type=float, default=0.6)
    parser.add_argument("--n", type=int, default=200)
    args = parser.parse_args()

    plan = Plan(group_size=args.group_size, parallel=args.parallel)
    limits = Limits(args.budget, args.deadline_min, args.min_acceptance)
    if args.backend == "local":
        backend = LocalBackend(args.run)
    else:
        backend = NebiusBackend(args.run, args.bucket, plan.spot_usd_per_hour)
    run = Run(backend, plan, limits)
    report = asyncio.run(run.go(load_orders()[: args.n]))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
