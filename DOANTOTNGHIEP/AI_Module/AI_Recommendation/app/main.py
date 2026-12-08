import asyncio
import os
import sys
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.api.routes import router
from app.api.webtro_interactions import router as webtro_interaction_router
from app.recommender.faiss.indexer import get_index
from app.recommender.faiss.webtro_index import refresh_webtro_index_periodically
from app.reranker.lightgbm.trainer import get_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup: load models vào RAM một lần duy nhất ─────────────────────────
    print("[startup] Loading FAISS index...")
    t0 = time.perf_counter()
    bundle = get_index()
    print(f"[startup] FAISS ready — {len(bundle)} rooms ({time.perf_counter()-t0:.3f}s)")

    print("[startup] Loading LightGBM model...")
    t0 = time.perf_counter()
    get_model()
    print(f"[startup] LightGBM ready ({time.perf_counter()-t0:.3f}s)")

    refresh_interval = int(os.getenv("WEBTRO_FAISS_REFRESH_SECONDS", "60"))
    refresh_task = None
    if refresh_interval > 0 and os.getenv("AI_TRAINING_EXPORT_TOKEN", "").strip():
        refresh_task = asyncio.create_task(refresh_webtro_index_periodically(refresh_interval))
    try:
        yield
    finally:
        if refresh_task is not None:
            refresh_task.cancel()
            with suppress(asyncio.CancelledError):
                await refresh_task

    # ── Shutdown ───────────────────────────────────────────────────────────────
    print("[shutdown] Bye!")


app = FastAPI(
    title="AI Room Recommendation API",
    description="Content-Based KNN + LightGBM re-ranker cho hệ thống gợi ý phòng trọ",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")
app.include_router(webtro_interaction_router, prefix="/api/v1")

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/demo", StaticFiles(directory=STATIC_DIR, html=True), name="demo")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/demo/")
