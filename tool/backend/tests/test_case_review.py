import json

import pytest

from app.generation.core import Options
from app.generation.export import collection
from app.generation.review import ReviewInput
from app.generation.store import Library


@pytest.fixture
def saved_case(tmp_path):
    library = Library(tmp_path)
    document = {
        "openapi": "3.1.0",
        "info": {"title": "Scores", "version": "1"},
        "paths": {
            "/scores": {
                "get": {
                    "operationId": "getScores",
                    "responses": {
                        "200": {
                            "description": "OK",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "required": ["score"],
                                        "properties": {"score": {"type": "integer"}},
                                    }
                                }
                            },
                        },
                        "500": {"description": "Error"},
                    },
                }
            }
        },
    }
    spec_id = library.upload("spec.json", json.dumps(document))["id"]
    job = library.enqueue(Options(spec_id=spec_id))
    assert library.work_once()
    return library, job["id"], library.detail(job["id"])["cases"][0]["case_id"]


def test_approved_assertions_are_versioned_and_exported(saved_case):
    library, job_id, case_id = saved_case
    original = library.case_versions(job_id, case_id)[0]
    assert original["revision"] == 1
    assert original["assertions"] == []
    assert original["review_status"] == "needs_review"
    assert all(
        e["listen"] != "test" for e in collection(library.detail(job_id))["item"][0]["event"]
    )

    reviewed = library.approve_case(
        job_id,
        case_id,
        ReviewInput(
            based_on=1,
            reviewer="QA",
            evidence="Functional requirement SCORE-01",
            status_code=200,
            media_type="application/json",
            response_schema=True,
        ),
    )
    assert reviewed["revision"] == 2
    assert reviewed["spec_id"] == original["spec_id"]
    assert [a["kind"] for a in reviewed["assertions"]] == ["status", "content_type", "schema"]
    assert library.case_versions(job_id, case_id)[0] == original
    suite = library.detail(job_id)
    assert suite["cases"][0]["review"]["assertions"] == reviewed["assertions"]
    scripts = collection(suite)["item"][0]["event"]
    assertions = next(e for e in scripts if e["listen"] == "test")
    script = "\n".join(assertions["script"]["exec"])
    assert "pm.response.code" in script
    assert "pm.response.to.have.jsonSchema" in script

    with pytest.raises(ValueError, match="revision"):
        library.approve_case(
            job_id,
            case_id,
            ReviewInput(based_on=1, reviewer="QA", evidence="SCORE-02", status_code=500),
        )


def test_review_requires_schema_cited_by_the_selected_status(saved_case):
    library, job_id, case_id = saved_case
    with pytest.raises(ValueError, match="schema"):
        library.approve_case(
            job_id,
            case_id,
            ReviewInput(
                based_on=1,
                reviewer="QA",
                evidence="SCORE-03",
                status_code=500,
                media_type="application/json",
                response_schema=True,
            ),
        )
    assert len(library.case_versions(job_id, case_id)) == 1
