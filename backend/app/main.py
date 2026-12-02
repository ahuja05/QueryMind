import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.api import auth, datasets, query
from app.core.config import settings
from app.core.db import Base, engine
from app.services import llm

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("querymind")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if engine is None:
        log.error("DATABASE_URL is not set. Add your Neon connection string to backend/.env")
    else:
        Base.metadata.create_all(engine)
    yield


app = FastAPI(title="QueryMind API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(datasets.router)
app.include_router(query.router)


@app.exception_handler(OperationalError)
async def db_unavailable(request: Request, exc: OperationalError):
    # Network blips (DNS, Neon waking up) shouldn't surface as a bare 500.
    log.warning("database unavailable: %s", exc.orig)
    return JSONResponse(status_code=503, content={"detail": "Database is temporarily unreachable. Please try again."})


@app.get("/api/health")
def health():
    db_ok = False
    if engine is not None:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
    return {
        "status": "ok",
        "database": db_ok,
        "llm": {"provider": llm.provider(), "model": llm.model_name(), "configured": llm.is_configured()},
    }
