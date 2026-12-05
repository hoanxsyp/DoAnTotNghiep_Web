# -*- coding: utf-8 -*-
"""Export approved Webtro listings through the internal backend API."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parents[1]
PROJECT_ENV = ROOT.parents[2] / ".env"
DEFAULT_OUTPUT = ROOT / "data" / "raw" / "webtro_internal.jsonl"
SUPPORTED_CATEGORIES = {
    "BOARDING_HOUSE": "phòng trọ",
    "MINI_APARTMENT": "chung cư mini",
    "APARTMENT": "căn hộ",
    "WHOLE_HOUSE": "nhà nguyên căn",
    "ROOMMATE": "ở ghép",
}


def load_project_env(path: Path = PROJECT_ENV) -> None:
    """Load simple KEY=VALUE entries without overriding the task environment."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


def _iso_to_posted_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.strftime("%d/%m/%Y")


def to_raw_record(item: dict, crawled_at: str) -> dict | None:
    category_code = str(item.get("categoryCode") or "").upper()
    category_phrase = SUPPORTED_CATEGORIES.get(category_code)
    if not category_phrase:
        return None

    listing_id = item.get("id")
    if listing_id is None or item.get("price") is None or item.get("area") is None:
        return None

    district_label = str(item.get("districtName") or "").strip()
    district = re.sub(r"^(?:quận|huyện|thị xã)\s+", "", district_label,
                      flags=re.IGNORECASE).strip()
    ward = str(item.get("wardName") or "").strip()
    address_parts = [str(item.get("addressDetail") or "").strip(), ward,
                     district_label or district, "Hà Nội"]
    address = ", ".join(dict.fromkeys(part for part in address_parts if part))

    semantic_parts = [
        str(item.get("description") or "").strip(),
        category_phrase,
        " ".join(str(name) for name in item.get("amenityNames") or []),
    ]
    if item.get("parkingAvailable") is True:
        semantic_parts.append("chỗ để xe")
    if str(item.get("furnitureStatus") or "").upper() == "FULL":
        semantic_parts.append("full nội thất")
    if str(item.get("toiletType") or "").upper() == "PRIVATE":
        semantic_parts.append("vệ sinh riêng khép kín")
    description = " ".join(part for part in semantic_parts if part)

    return {
        "title": item.get("title"),
        "price_raw": str(item["price"]),
        "area_raw": str(item["area"]),
        "address": address,
        "district": district or None,
        "description": description,
        "full_description": description,
        "latitude": item.get("latitude"),
        "longitude": item.get("longitude"),
        "posted_date": _iso_to_posted_date(item.get("publishedAt")),
        "source_url": f"webtro://listing/{listing_id}",
        "source_name": "webtro_internal",
        "crawled_at": crawled_at,
    }


def fetch_snapshot(endpoint: str, token: str, page_size: int, timeout: float) -> list[dict]:
    session = requests.Session()
    session.headers.update({"X-AI-Export-Token": token, "Accept": "application/json"})
    items: list[dict] = []
    expected_total: int | None = None
    page = 0

    while True:
        response = session.get(
            endpoint,
            params={"page": page, "size": page_size},
            timeout=(5, timeout),
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("success") is not True or not isinstance(payload.get("data"), dict):
            raise RuntimeError("Webtro export API returned an invalid envelope")
        data = payload["data"]
        page_items = data.get("items")
        if not isinstance(page_items, list):
            raise RuntimeError("Webtro export API response is missing data.items")
        if expected_total is None:
            expected_total = int(data.get("totalElements", len(page_items)))
        items.extend(page_items)
        print(f"  webtro page {page}: +{len(page_items)} (total {len(items)}/{expected_total})")
        if data.get("last") is True:
            break
        page += 1
        total_pages = int(data.get("totalPages", page + 1))
        if page >= total_pages or page > 100_000:
            raise RuntimeError("Webtro export API pagination is inconsistent")

    ids = [item.get("id") for item in items]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Webtro export API returned duplicate listing ids")
    if expected_total is not None and len(items) != expected_total:
        raise RuntimeError(
            f"Webtro snapshot changed while paging: expected {expected_total}, received {len(items)}"
        )
    return items


def write_snapshot(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    try:
        with temp_path.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def parse_args() -> argparse.Namespace:
    load_project_env()
    base_url = os.environ.get("WEBTRO_BACKEND_URL", "http://localhost:8080").rstrip("/")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--endpoint",
        default=os.environ.get(
            "WEBTRO_TRAINING_EXPORT_URL",
            f"{base_url}/api/internal/ai/training-listings",
        ),
    )
    parser.add_argument("--token", default=os.environ.get("AI_TRAINING_EXPORT_TOKEN", ""))
    parser.add_argument("--page-size", type=int, default=500)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.token:
        print("AI_TRAINING_EXPORT_TOKEN is not configured", file=sys.stderr)
        return 2
    if not 1 <= args.page_size <= 1000:
        print("page-size must be between 1 and 1000", file=sys.stderr)
        return 2

    crawled_at = datetime.now(timezone.utc).isoformat()
    try:
        items = fetch_snapshot(args.endpoint, args.token, args.page_size, args.timeout)
        records = []
        skipped = 0
        for item in items:
            record = to_raw_record(item, crawled_at)
            if record is None:
                skipped += 1
            else:
                records.append(record)
        write_snapshot(args.output, records)
    except (requests.RequestException, ValueError, RuntimeError, OSError) as exc:
        print(f"Webtro export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Webtro snapshot saved: {len(records)} records, {skipped} skipped -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
