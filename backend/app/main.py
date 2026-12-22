import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app import db
from app.closer import run_closer
from app.config import get_settings
from app.errors import AppError
from app.realtime import broadcaster
from app.routers import account, admin, auth, catalogue, media, trading

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


async def _warm_embedder() -> None:
    """Load the embedding model in the background so the first search is not the slow one."""
    from app.ai.base import AIUnavailable, get_embedder

    try:
        await get_embedder().embed_query("warm up")
    except AIUnavailable:
        pass  # embeddings disabled or unavailable: searches fall back to keywords


@asynccontextmanager
async def lifespan(_: FastAPI):
    await db.open_pool()
    await db.apply_schema()
    if get_settings().seed_on_start:
        from app.seed import seed_if_empty

        await seed_if_empty()
    broadcaster.start()
    warm = asyncio.create_task(_warm_embedder(), name="warm-embedder")
    closer = asyncio.create_task(run_closer(), name="auction-closer")
    try:
        yield
    finally:
        closer.cancel()
        warm.cancel()
        await broadcaster.stop()
        await db.close_pool()


app = FastAPI(title="Catalogue + Bidding Marketplace", lifespan=lifespan)


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return JSONResponse(exc.body(), status_code=exc.status)


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(x) for x in first.get("loc", ())[1:])
    msg = f"{where}: {first.get('msg')}" if where else first.get("msg", "Invalid request")
    return JSONResponse({"error": {"code": "invalid_request", "message": msg}}, status_code=422)


for r in (auth.router, catalogue.router, trading.router, account.router, admin.router, media.router):
    app.include_router(r)

try:  # AI routes are optional at import time so the core marketplace never depends on them
    from app.routers import ai

    app.include_router(ai.router)
except ImportError:
    log.info("AI routes not installed")


@app.get("/api/health")
async def health():
    """Liveness only. It must not touch the database: if the host's health check waits on a slow
    database it restarts a perfectly healthy API, which turns a brief stall into an outage."""
    return {"ok": True}


@app.get("/api/ready")
async def ready():
    """Readiness: also proves the database answers."""
    async with db.pool().connection(timeout=4) as conn:
        await conn.execute("SELECT 1")
    return {"ok": True, "db": True}
