"""Fill the 200 homework orders with Tết Tales text: wish, greeting and Sana prompt.

    python hw3/make_orders.py    # writes hw3/orders.csv and checks it with the worker's load_kids

Each row keeps the course CSV's id, name, age and wishlist. The prompt shows one child
using their gift on Tết morning in the Đông Sơn bronze-drum line art from Homework 1.
The Job worker has no negative prompt, so the prompt says everything.
"""

import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COURSE = HERE.parents[1] / "course"
SOURCE = COURSE / "examples" / "mediafactory" / "data" / "kids.csv"
ORDERS = HERE / "orders.csv"

# Homework 1's look. One key object per picture (the gift), and never the word "grid".
STYLE = (
    "in the style of the Dong Son bronze drum engravings of ancient Vietnam: flat side-profile figures, "
    "flying long-beaked Lac birds, a twelve-pointed star sun, borders of concentric circles, "
    "monochrome black line art on a cream background, children's picture book, wordless, clean empty corners"
)


def clean_gift(wishlist: str) -> str:
    """The CSV's wishlists are free text such as 'Telescope, star chart'. Keep them, tidied."""
    return " ".join(wishlist.split()).strip().rstrip(".")


def fill(row: dict[str, str]) -> dict[str, str]:
    gift = clean_gift(row["wishlist"])
    name, age = row["name"].strip(), int(row["age"])
    return {
        "id": row["id"],
        "name": name,
        "age": str(age),
        "wishlist": gift,
        "wish": f"{name} hopes the new year brings {gift}.",
        "greeting": (
            f"Happy Tết, {name}! The Lạc birds flew all the way from the bronze drum "
            f"to bring you {gift}. May your new year be full of luck and play."
        ),
        "prompt": f"A happy {age}-year-old child playing with {gift} on Tết morning, "
        f"a peach blossom branch nearby, {STYLE}",
    }


def main() -> None:
    with SOURCE.open(newline="", encoding="utf-8") as stream:
        rows = [fill(row) for row in csv.DictReader(stream)]
    with ORDERS.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    # The same check the worker runs: KidProfile validation via load_kids.
    sys.path.insert(0, str(COURSE / "01-consistent-media-generation-on-serverless-gpus" / "code"))
    from batch_inference import load_kids

    kids = load_kids(len(rows), ORDERS)
    assert len(kids) == 200 == len({k.id for k in kids}), "expected 200 distinct orders"
    print(f"{ORDERS}: {len(kids)} orders validated with load_kids")
    print(kids[0].prompt)


if __name__ == "__main__":
    main()
