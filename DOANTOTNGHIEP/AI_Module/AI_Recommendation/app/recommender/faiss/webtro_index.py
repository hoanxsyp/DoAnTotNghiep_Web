"""Build the FAISS index from WebTro's public listing catalog."""

import asyncio
import json
import logging
import os
import tempfile
import unicodedata
from pathlib import Path

import faiss
import numpy as np

from app.data.webtro_provider import fetch_listings
from app.features.extractor import get_extractor
from app.recommender.faiss.indexer import STORAGE_DIR, IndexBundle, build_index

logger = logging.getLogger(__name__)

CATEGORY_TYPES = {
    "BOARDING_HOUSE": "phong_tro",
    "ROOMMATE": "phong_tro",
    "MINI_APARTMENT": "chung_cu_mini",
}
AMENITY_ALIASES = {
    "may_lanh": "dieu_hoa",
    "ke_bep": "bep",
    "bep_rieng": "bep",
    "wifi_mien_phi": "wifi",
    "cho_de_xe_may": "cho_de_xe",
    "cho_de_o_to": "cho_de_xe",
}


def normalize_label(label: str) -> str:
    folded = unicodedata.normalize("NFD", label.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())


def normalize_district(label: str) -> str:
    return normalize_label(label).removeprefix("quan ").removeprefix("huyen ")


def prepare_rooms(rooms: list[dict]) -> list[dict]:
    config = get_extractor().config
    vocab = {feature["field"]: feature["vocab"] for feature in config["categorical"]}
    cities = {normalize_label(city): city for city in vocab["city"]}
    districts = {normalize_district(district): district for district in vocab["district"]}

    prepared = []
    for room in rooms:
        city = room.get("city") or ""
        district = room.get("district") or ""
        category = room.get("room_type") or ""
        amenity_keys = {normalize_label(name).replace(" ", "_") for name in room["amenities"]}
        amenities = {AMENITY_ALIASES.get(key, key) for key in amenity_keys}
        if room.get("has_parking"):
            amenities.add("cho_de_xe")
        prepared.append({
            **room,
            "city": cities.get(normalize_label(city), city),
            "district": districts.get(normalize_district(district), district),
            "room_type": CATEGORY_TYPES.get(category, category.lower()),
            "amenities": sorted(amenities),
        })
    return prepared


def save_webtro_index(bundle: IndexBundle, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish vectors, IDs and listing metadata together to avoid mismatched files on retries.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        pending = Path(output.name)
    try:
        with pending.open("wb") as output:
            np.savez_compressed(
                output,
                index=faiss.serialize_index(bundle.index),
                id_map=json.dumps(bundle.id_map),
                rooms=json.dumps(bundle.room_cache, ensure_ascii=False),
                meta=json.dumps(bundle.meta),
            )
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def load_webtro_index(path: Path) -> IndexBundle:
    with np.load(path, allow_pickle=False) as saved:
        return IndexBundle(
            index=faiss.deserialize_index(saved["index"]),
            id_map=json.loads(saved["id_map"].item()),
            room_cache=json.loads(saved["rooms"].item()),
            meta=json.loads(saved["meta"].item()),
        )


def webtro_index_path() -> Path:
    return Path(os.getenv("WEBTRO_FAISS_INDEX_PATH", str(STORAGE_DIR / "webtro.index.npz")))


def refresh_webtro_index() -> IndexBundle:
    rooms = fetch_listings(
        os.getenv("WEBTRO_API_BASE_URL", "http://localhost:8080"),
        os.getenv("AI_TRAINING_EXPORT_TOKEN", ""),
    )
    if rooms:
        bundle = build_index(prepare_rooms(rooms))
    else:
        # An empty successful export means there are no public listings left.
        dim = get_extractor().vector_dim
        bundle = IndexBundle(faiss.IndexFlatIP(dim), [], {}, {"n_rooms": 0, "vector_dim": dim})
    bundle.meta.update(source="webtro", listings_exported=len(rooms))
    save_webtro_index(bundle, webtro_index_path())
    return bundle


async def refresh_webtro_index_periodically(interval_seconds: int) -> None:
    while True:
        try:
            bundle = await asyncio.to_thread(refresh_webtro_index)
            logger.info("WebTro FAISS index refreshed: %d listings", len(bundle))
        except Exception as exc:
            logger.warning("WebTro FAISS refresh failed (%s). Keeping the previous index.", type(exc).__name__)
        await asyncio.sleep(interval_seconds)


if __name__ == "__main__":
    bundle = refresh_webtro_index()
    print(f"Indexed {len(bundle)} of {bundle.meta['listings_exported']} WebTro listings at {webtro_index_path()}")
