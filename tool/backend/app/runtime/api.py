from fastapi import APIRouter

from app.runtime.profiles import ProfileCreate, ProfileDraft, ProfileProbe
from app.runtime.service import ReplayInput, RunInput


def routes(runner):
    router = APIRouter(prefix="/api/testing")

    @router.get("/environments")
    def environments():
        return runner.environments()

    @router.post("/environments", status_code=201)
    def create_environment(draft: ProfileCreate):
        return runner.profiles.save(draft.name, draft, create=True)

    @router.post("/environments/test")
    def test_environment(draft: ProfileProbe):
        return runner.profiles.probe(draft)

    @router.get("/environments/{name}")
    def environment(name: str):
        return runner.profiles.detail(name)

    @router.put("/environments/{name}")
    def update_environment(name: str, draft: ProfileDraft):
        return runner.profiles.save(name, draft, create=False)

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
