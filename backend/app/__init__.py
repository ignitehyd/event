try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import db
from app.middleware.auth import warmup_jwks
from app.api.v1 import admin, auth, bookings, events, offline, otp, payments, support, tickets, validation


def _background_warmup() -> None:
    for fn in (db.warmup_pool, warmup_jwks, events.warmup_flagship_event):
        try:
            fn()
        except Exception:
            pass


def create_app(testing: bool = False) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if not testing:
            threading.Thread(target=_background_warmup, daemon=True).start()
        yield

    app = FastAPI(
        title="IGNITE.HYD API",
        version="1.0.0",
        docs_url="/api/v1/docs" if settings.DEBUG else None,
        openapi_url="/api/v1/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )
    app.state.testing = testing

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        response.headers["Cache-Control"] = "no-store"
        if settings.APP_ENV == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok", "service": "ignite-hyd-api", "domains": settings.PRIMARY_DOMAINS}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(events.router, prefix="/api/v1")
    app.include_router(otp.router, prefix="/api/v1")
    app.include_router(bookings.router, prefix="/api/v1")
    app.include_router(offline.router, prefix="/api/v1")
    app.include_router(payments.router, prefix="/api/v1")
    app.include_router(tickets.router, prefix="/api/v1")
    app.include_router(validation.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(support.router, prefix="/api/v1")

    return app
