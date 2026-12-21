"""Judge a local folder of worker output (dry run): python judge_sample.py <shard.csv> <out-folder> <cache>"""
import asyncio
import sys
from pathlib import Path

from judge import JUDGE_PRICE, live_judge, review_file
from orders import load_orders


async def main(shard: Path, out: Path, cache: Path) -> None:
    judge, totals, verdicts = live_judge(), [0, 0], {}
    for order in load_orders(shard):
        png = out / "cards" / order["id"] / "illustration.png"
        if not png.exists():
            continue
        r = await review_file(judge, order, png, cache)
        totals[0] += r["tokens_in"]
        totals[1] += r["tokens_out"]
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
        print(order["id"], order["wishlist"], "->", r["verdict"], r.get("reasons") or "")
    print(verdicts, "tokens", totals, f"usd {JUDGE_PRICE.cost(*totals):.5f}")


if __name__ == "__main__":
    asyncio.run(main(*(Path(a) for a in sys.argv[1:4])))
