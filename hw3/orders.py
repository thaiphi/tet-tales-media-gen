"""Shared helpers for the HW3 orders, shards and PNG checks (local and Nebius runs)."""

import csv
import hashlib
from io import BytesIO
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ORDERS = HERE / "orders.csv"
PNG_END = bytes.fromhex("00000000 49454e44 ae426082")
IMAGE_SIZE = (512, 512)

type Order = dict[str, str]


def load_orders(path: Path = ORDERS) -> list[Order]:
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def write_orders(path: Path, rows: list[Order]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def split(rows: list[Order], size: int) -> dict[str, list[Order]]:
    """Disjoint groups named by their first and last row number, e.g. g001-025."""
    return {
        f"g{start + 1:03d}-{min(start + size, len(rows)):03d}": rows[start : start + size]
        for start in range(0, len(rows), size)
    }


def complete_png(data: bytes | None) -> bool:
    """Lesson 3.2's check: PNG format, end marker, the worker's size and decodable pixels."""
    if not data or not data.endswith(PNG_END):
        return False
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "PNG" or image.size != IMAGE_SIZE:
                return False
            image.verify()
        with Image.open(BytesIO(data)) as image:
            image.load()
    except (OSError, ValueError, SyntaxError):
        return False
    return True


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
