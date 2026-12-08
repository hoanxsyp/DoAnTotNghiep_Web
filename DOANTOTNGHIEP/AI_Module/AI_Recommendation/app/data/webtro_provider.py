"""Read paginated public listings from WebTro for the recommendation catalog."""

import argparse
import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def fetch_listing_page(base_url: str, token: str, *, page: int = 0, size: int = 100) -> dict:
    if not token.strip():
        raise ValueError("AI_TRAINING_EXPORT_TOKEN is required")

    query = urlencode({"page": page, "size": size})
    request = Request(
        f"{base_url.rstrip('/')}/api/internal/ai/recommendation-listings?{query}",
        headers={"Accept": "application/json", "X-AI-Export-Token": token.strip()},
    )
    with urlopen(request, timeout=10) as response:
        payload = json.load(response)

    data = payload["data"]
    rooms = []
    for item in data["items"]:
        amenities = list(item["amenityNames"])
        rooms.append({
            "id": str(item["listingId"]),
            "title": item["title"],
            "price": item["price"],
            "area": item["area"],
            "city": item.get("provinceName"),
            "district": item.get("districtName"),
            "room_type": item.get("categoryCode"),
            "amenities": amenities,
            "has_parking": item.get("parkingAvailable"),
            "lat": item.get("latitude"),
            "lng": item.get("longitude"),
            "is_available": True,
        })
    return {**data, "items": rooms}


def fetch_listings(base_url: str, token: str, *, size: int = 100) -> list[dict]:
    first = fetch_listing_page(base_url, token, size=size)
    rooms = list(first["items"])
    for page in range(1, first["totalPages"]):
        result = fetch_listing_page(base_url, token, page=page, size=size)
        if result["page"] != page or result["totalElements"] != first["totalElements"]:
            raise ValueError("WebTro catalog changed during export. Retry the index build.")
        rooms.extend(result["items"])

    if len(rooms) != first["totalElements"] or len({room["id"] for room in rooms}) != len(rooms):
        raise ValueError("WebTro catalog export is incomplete or has duplicate IDs. Retry the index build.")
    return rooms


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", type=int, default=0)
    parser.add_argument("--size", type=int, default=5)
    args = parser.parse_args()
    result = fetch_listing_page(
        os.getenv("WEBTRO_API_BASE_URL", "http://localhost:8080"),
        os.getenv("AI_TRAINING_EXPORT_TOKEN", ""),
        page=args.page,
        size=args.size,
    )
    print(json.dumps(result, ensure_ascii=False))
