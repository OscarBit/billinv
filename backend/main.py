"""Main FastAPI application for billinv (Empresa MZ)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.database import Base, engine
from backend.routers import admin, auth, billing, inventory


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Ensure database schema exists on startup."""
    Base.metadata.create_all(bind=engine)
    yield


settings = get_settings()
origins = [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]

app = FastAPI(
    title="billinv API (Empresa MZ)",
    version="0.1.0",
    description="POS Micro QR, Inventario de Esmeraldas y Facturacion Electronica Siigo/DIAN.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(inventory.router)
app.include_router(billing.router)


@app.get("/health")
def healthcheck() -> dict[str, str]:
    """Unauthenticated liveness probe for Docker healthcheck."""
    return {"status": "ok"}
