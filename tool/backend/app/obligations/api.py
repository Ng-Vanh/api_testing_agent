from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.obligations.service import Execution, SetInput
from app.obligations.store import Conflict, DecisionInput
from app.runtime.profiles import IDENTIFIER


class ReplayInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    environment: str = Field(pattern=IDENTIFIER)


def routes(service):
    router = APIRouter(prefix="/api/obligations")

    @router.post("/sets", status_code=202)
    def create(request: SetInput):
        return service.create(request)

    @router.get("/sets")
    def sets(spec_id: str | None = None):
        return service.store.sets(spec_id)

    @router.get("/sets/{key}")
    def detail(key: str):
        return service.detail(key)

    @router.post("/sets/{key}/trial", status_code=202)
    def trial(key: str, execution: Execution):
        return service.start_trial(key, execution)

    @router.get("/sets/{key}/queue")
    def queue(key: str):
        return service.queue(key)

    @router.get("/sets/{key}/obligations/{identifier}")
    def obligation(key: str, identifier: str):
        return service.obligation(key, identifier)

    @router.post("/sets/{key}/decisions", status_code=201)
    def decide(key: str, answer: DecisionInput):
        try:
            return service.decide(key, answer)
        except Conflict as exc:
            raise HTTPException(409, str(exc)) from None

    @router.get("/sets/{key}/runs")
    def runs(key: str):
        return service.store.runs(key)

    @router.post("/sets/{key}/runs", status_code=202)
    def run(key: str, execution: Execution):
        return service.start_run(key, execution)

    @router.get("/runs/{key}")
    def run_detail(key: str):
        return service.run_detail(key)

    @router.post("/runs/{key}/replay", status_code=202)
    def replay(key: str, request: ReplayInput):
        return service.replay(key, request.environment)

    return router
