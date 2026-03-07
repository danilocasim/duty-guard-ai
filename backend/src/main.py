from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.dependencies import CorrelationIdMiddleware
from src.api.v1.auth import me_router
from src.api.v1.auth import router as auth_router
from src.api.v1.compliance import router as compliance_router
from src.api.v1.dashboard import router as dashboard_router
from src.api.v1.fatigue import router as fatigue_router
from src.api.v1.health import router as health_router
from src.api.v1.ingestion import router as ingestion_router
from src.api.v1.schedules import router as schedules_router
from src.logging_config import RequestLoggingMiddleware, configure_logging
from src.metrics import MetricsMiddleware, metrics_endpoint


def create_app() -> FastAPI:
    configure_logging()

    app = FastAPI(title="DutyGuard AI", version="0.1.0")

    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"] ,
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(me_router)
    app.include_router(compliance_router)
    app.include_router(dashboard_router)
    app.include_router(fatigue_router)
    app.include_router(health_router)
    app.include_router(ingestion_router)
    app.include_router(schedules_router)

    # Metrics endpoint (T074)
    app.add_api_route("/metrics", metrics_endpoint, methods=["GET"], tags=["metrics"])

    return app


app = create_app()
