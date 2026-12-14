from fastapi import APIRouter

from app.runtime.service import ReplayInput, RunInput


def routes(runner):
    router = APIRouter(prefix="/api/testing")

    @router.get("/environments")
    def environments():
        return runner.environments()

    @router.get("/runs")
    def runs(generation_id: str):
        return runner.list_runs(generation_id)

    @router.post("/runs", status_code=202)
    def run(options: RunInput):
        return runner.enqueue(options)

    @router.get("/runs/{key}")
    def detail(key: str):
        return runner.detail(key)

    @router.post("/runs/{key}/replay", status_code=202)
    def replay(key: str, options: ReplayInput):
        return runner.replay(key, environment=options.environment)

    return router
