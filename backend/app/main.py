import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.scheduler import start_scheduler, stop_scheduler
from app.routes import (
    analysis,
    portfolio,
    market,
    settings as settings_route,
    calibration,
    observability,
)
from app.orchestrator import active_connections

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info(f"Starting {settings.app_name}")
    await init_db()
    logger.info("Database initialized")
    start_scheduler()
    yield
    # Shutdown
    stop_scheduler()
    logger.info("Shutting down")


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
app.include_router(analysis.router)
app.include_router(portfolio.router)
app.include_router(market.router)
app.include_router(settings_route.router)
app.include_router(calibration.router)
app.include_router(observability.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "app": settings.app_name}


@app.websocket("/api/ws/analysis")
async def analysis_websocket(websocket: WebSocket):
    """WebSocket endpoint for real-time analysis progress updates."""
    await websocket.accept()
    active_connections.append(websocket)
    try:
        while True:
            # Keep connection alive, listen for ping/pong
            await websocket.receive_text()
    except WebSocketDisconnect:
        active_connections.remove(websocket)
