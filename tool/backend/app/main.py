import json
import os
import time
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictInt, StrictStr
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.adapters.llm import LLMConfig
from app.api.middleware import LocalBoundary
from app.config import DATA_DIR
from app.generation.core import Options
from app.generation.export import collection, csv_text
from app.generation.review import ReviewInput
from app.generation.store import Library
from app.obligations.api import routes as obligation_routes
from app.obligations.service import ObligationService
from app.runtime.api import routes
from app.runtime.service import Runner


class SpecUpload(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=5 * 1024 * 1024)


def create_app(manager=None, *, directory=None):
    if manager is not None:
        from app.research_main import create_app as legacy

        return legacy(manager)
    library = Library(directory or DATA_DIR)
    app = FastAPI(title="OpenAPI Test Case Studio", version="1.0")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.add_middleware(
        LocalBoundary,
        origins=[
            f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (8111, 5173)
        ]
        + os.getenv("APITEST_UI_ORIGIN", "").split(","),
    )

    runner = Runner(library)
    app.include_router(routes(runner))
    app.include_router(obligation_routes(ObligationService(library, runner)))

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "Không tìm thấy tài nguyên"}, 404)

    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": str(exc)[:300]}, 422)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        if request.url.path.startswith("/api/testing/environments"):
            return JSONResponse({"detail": "Thông tin cấu hình môi trường chưa hợp lệ."}, 422)
        return await request_validation_exception_handler(request, exc)

    @app.get("/health")
    @app.get("/api/health")
    def health():
        with library.db() as db:
            row = db.execute("SELECT stamp FROM heartbeat").fetchone()
        return {
            "status": "ok",
            "workflow": "generation",
            "worker": {"active": bool(row and time.time() - row[0] < 30)},
        }

    @app.get("/api/capabilities")
    def caps():
        try:
            config = LLMConfig.from_env()
        except ValueError:
            config = None
        return {"llm": {"configured": bool(config), "model": config.model if config else None}}

    @app.get("/api/specs")
    def specs():
        with library.db() as db:
            return [dict(r) for r in db.execute("SELECT id,name FROM specs ORDER BY rowid DESC")]

    @app.post("/api/specs", status_code=201)
    def upload(body: SpecUpload):
        try:
            return library.upload(body.name, body.content)
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            raise HTTPException(422, "Đặc tả không hợp lệ hoặc chứa cấu trúc chưa hỗ trợ") from exc

    @app.get("/api/specs/{key}")
    def describe(key: str):
        ops = library.endpoints(key)
        return {
            "operations": [
                {
                    "operation_id": e.operation_id,
                    "method": e.method,
                    "path": e.path,
                    "security": e.security,
                }
                for e in ops
            ]
        }

    @app.post("/api/generation-plan")
    def preview(options: Options):
        return library.preview(options)

    @app.post("/api/generations", status_code=202)
    def enqueue(options: Options):
        return library.enqueue(options)

    @app.get("/api/generations")
    def jobs():
        with library.db() as db:
            return [
                dict(r) for r in db.execute("SELECT id,status,total FROM jobs ORDER BY rowid DESC")
            ]

    @app.get("/api/generations/{key}")
    def detail(key: str):
        return library.detail(key)

    @app.get("/api/generations/{key}/cases")
    def cases(key: str, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500)):
        return library.detail(key)["cases"][offset : offset + limit]

    @app.post("/api/generations/{key}/cases/{case_id}/validate-inputs")
    def validate_inputs(key: str, case_id: str, values: dict[str, StrictInt | StrictStr]):
        return library.validate_inputs(key, case_id, values)

    @app.get("/api/generations/{key}/cases/{case_id}/versions")
    def versions(key: str, case_id: str):
        return library.case_versions(key, case_id)

    @app.post("/api/generations/{key}/cases/{case_id}/review", status_code=201)
    def review_case(key: str, case_id: str, review: ReviewInput):
        return library.approve_case(key, case_id, review)

    @app.post("/api/generations/{key}/cancel")
    def cancel(key: str):
        with library.db() as db:
            db.execute(
                "UPDATE jobs SET status='cancelled' WHERE id=? AND status IN ('queued','running')",
                (key,),
            )
        return library.detail(key)

    @app.get("/api/generations/{key}/export")
    def export(
        key: str, format: Literal["json", "csv", "postman", "environment"] = "json", ids: str = ""
    ):
        suite = library.detail(key)
        if suite["status"] in ("running", "queued"):
            raise HTTPException(409, "Generation in progress")
        if ids:
            chosen = set(ids.split(","))
            suite["cases"] = [c for c in suite["cases"] if c["case_id"] in chosen]
            if len(chosen) != len(suite["cases"]):
                raise HTTPException(422, "Unknown case")
        payload = (
            csv_text(suite["cases"])
            if format == "csv"
            else json.dumps(
                collection(suite) if format == "postman" else suite, ensure_ascii=False, indent=2
            )
        )
        if format == "environment":
            payload = json.dumps(
                {
                    "name": "Offline generation " + key,
                    "_postman_variable_scope": "environment",
                    "values": [
                        {"key": v["key"], "value": "", "enabled": True}
                        for v in collection(suite)["variable"]
                    ],
                },
                indent=2,
            )
        name = f"{key}-{suite['status']}.{format}" + (
            ".json" if format in ("postman", "environment") else ""
        )
        return Response(
            payload,
            media_type="text/csv" if format == "csv" else "application/json",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )

    ui = Path(__file__).resolve().parents[2] / "frontend/dist"
    if os.getenv("APITEST_SERVE_UI") == "true" and ui.is_dir():
        app.mount("/", StaticFiles(directory=ui, html=True))
    return app


app = create_app()
