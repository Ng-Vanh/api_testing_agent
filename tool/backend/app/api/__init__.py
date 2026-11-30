import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import Field, model_validator

from app.contracts import Contract, SuiteOptions
from app.engine.reporting import read_report
from app.engine.reporting.markdown import render_markdown


class SpecUpload(Contract):
    name: str = Field(min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=5 * 1024 * 1024)


class RunInput(Contract):
    spec_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    profile_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    operation_id: str | None = Field(default=None, max_length=200)
    scenario_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    suite: SuiteOptions | None = None

    @model_validator(mode="after")
    def one_mode(self):
        if sum((bool(self.operation_id), bool(self.scenario_id), self.suite is not None)) != 1:
            raise ValueError("Choose one operation, scenario or generated suite")
        return self


def router_for(manager):
    router = APIRouter(prefix="/api")

    def invoke(action):
        try:
            return action()
        except KeyError:
            raise HTTPException(404, "Resource not found") from None
        except PermissionError:
            raise HTTPException(403, "Target profile does not permit this operation") from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get("/health")
    def health():
        return {"status": "ok", "milestone": "M3", "worker": manager.worker_status()}

    @router.get("/profiles")
    def profiles():
        return manager.list_profiles()

    @router.get("/specs")
    def specs():
        return manager.list_specs()

    @router.post("/specs", status_code=201)
    def upload(body: SpecUpload):
        # Validation messages may contain examples from the uploaded spec; do not echo them.
        try:
            return manager.upload_spec(body.name, body.content)
        except ValueError:
            raise HTTPException(
                422, "OpenAPI is invalid or contains unsupported/external references"
            ) from None

    @router.get("/specs/{spec_id}")
    def spec(spec_id: str):
        return invoke(lambda: manager.describe_spec(spec_id))

    @router.get("/scenarios")
    def scenarios():
        return [{"id": key, "name": key.replace("-", " ")} for key in manager.scenarios()]

    @router.post("/runs", status_code=202)
    def enqueue(body: RunInput):
        run_id = invoke(
            lambda: manager.enqueue(
                body.spec_id,
                body.profile_id,
                operation_id=body.operation_id,
                scenario_id=body.scenario_id,
                suite=body.suite.model_dump() if body.suite else None,
            )
        )
        return {"run_id": run_id, "status": "queued"}

    @router.post("/preview")
    def preview(body: RunInput):
        if body.suite is None:
            raise HTTPException(422, "Preview requires generated suite options")
        return invoke(
            lambda: manager.preview(body.spec_id, body.profile_id, body.suite.model_dump())
        )

    @router.get("/runs")
    def runs():
        return manager.list_runs()

    @router.get("/runs/{run_id}")
    def detail(run_id: str):
        return invoke(lambda: manager.detail(run_id))

    @router.post("/runs/{run_id}/cancel")
    def cancel(run_id: str):
        return invoke(lambda: manager.cancel(run_id))

    @router.post("/runs/{run_id}/replay", status_code=202)
    def replay(run_id: str):
        return {"run_id": invoke(lambda: manager.replay(run_id)), "status": "queued"}

    @router.get("/runs/{run_id}/report")
    def report(run_id: str):
        invoke(lambda: manager.detail(run_id))
        try:
            return read_report(manager.directory, run_id)
        except (ValueError, OSError, json.JSONDecodeError):
            raise HTTPException(409, "Report is not ready or failed its integrity check") from None

    @router.get("/runs/{run_id}/report.md")
    def markdown_report(run_id: str):
        payload = report(run_id)
        return Response(
            render_markdown(payload),
            media_type="text/markdown",
            headers={"Content-Disposition": f'attachment; filename="run-{run_id}.md"'},
        )

    return router
