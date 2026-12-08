"""Internal ingestion for committed WebTro interactions."""

import hmac
import os
import sqlite3
from contextlib import closing
from datetime import timezone
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field

from app.recommender.faiss.webtro_index import load_webtro_index, webtro_index_path
from app.recommender.interactions import aggregate_interactions
from app.reranker.ranker import rerank


router = APIRouter()


class WebtroInteraction(BaseModel):
    event_id: UUID
    user_id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    room_id: str = Field(pattern=r"^[1-9][0-9]{0,18}$")
    event_type: Literal["view", "favorite", "unfavorite"]
    occurred_at: AwareDatetime


def interaction_db_path() -> Path:
    return webtro_index_path().with_name("interactions.sqlite3")


def verify_token(token: str = Header(default="", alias="X-AI-Export-Token")) -> None:
    expected = os.getenv("AI_TRAINING_EXPORT_TOKEN", "").strip().encode()
    if not expected or not hmac.compare_digest(expected, token.strip().encode()):
        raise HTTPException(status_code=401, detail="Invalid AI export token")


def save_interaction(event: WebtroInteraction) -> None:
    path = interaction_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=1)) as connection, connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS interactions (
                event_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                room_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS interactions_by_user
            ON interactions (user_id, occurred_at DESC)
        """)
        connection.execute("""
            INSERT INTO interactions (event_id, user_id, room_id, event_type, occurred_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(event_id) DO NOTHING
        """, (
            str(event.event_id), event.user_id, event.room_id, event.event_type,
            event.occurred_at.astimezone(timezone.utc).isoformat(timespec="microseconds"),
        ))


@router.post("/internal/webtro/interactions", status_code=204, include_in_schema=False,
             dependencies=[Depends(verify_token)])
def record_webtro_interaction(event: WebtroInteraction) -> None:
    save_interaction(event)


def recent_interactions(user_id: str, since: AwareDatetime) -> list[dict]:
    path = interaction_db_path()
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path, timeout=1)) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute("""
            SELECT room_id, event_type, occurred_at
            FROM interactions
            WHERE user_id = ? AND occurred_at >= ?
            ORDER BY occurred_at DESC, rowid DESC
            LIMIT 250
        """, (user_id, since.astimezone(timezone.utc).isoformat(timespec="microseconds")))]


@router.get("/internal/webtro/recommendations/{user_id}", include_in_schema=False,
            dependencies=[Depends(verify_token)])
def webtro_recommendations(user_id: str, since: AwareDatetime, k: int = Query(10, ge=1, le=50)) -> list[dict]:
    history = recent_interactions(user_id, since)
    if not history:
        return []
    path = webtro_index_path()
    if not path.is_file():
        raise HTTPException(status_code=503, detail="WebTro index is unavailable")

    bundle = load_webtro_index(path)
    history = [event for event in reversed(history) if event["room_id"] in bundle.room_cache]
    if not aggregate_interactions(history):
        return []
    return [
        {"listingId": int(result.room["id"]), "score": result.faiss_score}
        for result in rerank({"id": user_id}, history, bundle, k=k)
        if not result.is_cold_start
    ]
