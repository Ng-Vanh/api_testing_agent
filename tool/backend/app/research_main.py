import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import router_for
from app.api.middleware import LocalBoundary
from app.runs.manager import Manager


def create_app(manager=None):
    manager = manager or Manager()
    application = FastAPI(title="API Testing Tool", version="0.5.0")
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    application.add_middleware(
        LocalBoundary,
        origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8111",
            "http://localhost:8111",
            *[origin for origin in os.getenv("APITEST_UI_ORIGIN", "").split(",") if origin],
        ],
    )
    application.include_router(router_for(manager))

    @application.get("/health")
    def health():
        return {
            "status": "ok",
            "milestone": "M4",
            "contract_version": "1",
            "worker": manager.worker_status(),
        }

    frontend = Path(__file__).resolve().parents[2] / "frontend/dist"
    if os.getenv("APITEST_SERVE_UI") == "true" and frontend.is_dir():
        application.mount("/", StaticFiles(directory=frontend, html=True), name="web-ui")
    return application


app = create_app()
