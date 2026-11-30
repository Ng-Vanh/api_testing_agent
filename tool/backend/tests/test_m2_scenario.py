import pytest

from app.contracts import ExecutionPlan, PlanStep, RunManifest
from app.engine.execution.resource_registry import ResourceRegistry
from app.engine.execution.scenario_executor import execute_scenario
from app.storage import Store


def plan():
    return ExecutionPlan(
        case_id="restore",
        steps=[
            PlanStep(
                step_id="before",
                role="setup",
                operation_id="state",
                capture={"seats": "/remaining"},
            ),
            PlanStep(
                step_id="create",
                role="action",
                operation_id="createItem",
                depends_on=["before"],
                request_template={"body": {"count": 2}},
                capture={"id": "/id"},
            ),
            PlanStep(
                step_id="read",
                role="observation",
                operation_id="readItem",
                depends_on=["create"],
                bindings={"path.id": "create.id"},
            ),
            PlanStep(
                step_id="cancel",
                role="action",
                operation_id="deleteItem",
                depends_on=["read"],
                bindings={"path.id": "create.id"},
            ),
            PlanStep(
                step_id="after",
                role="observation",
                operation_id="state",
                depends_on=["cancel"],
                capture={"seats": "/remaining"},
            ),
        ],
    )


def store_at(tmp_path, profile):
    store = Store(tmp_path / "data")
    store.save_run(RunManifest(run_id="r", spec_digest="x", base_url=profile.base_url))
    return store


def test_registry_preserves_types_and_rejects_missing_secret_capture():
    registry = ResourceRegistry({"ids": ["a", "b"], "count": 2})
    assert registry.render({"items": "${fixture.ids}", "n": "${fixture.count}"}) == {
        "items": ["a", "b"],
        "n": 2,
    }
    with pytest.raises(ValueError):
        registry.resolve("create.missing")
    with pytest.raises(ValueError):
        registry.capture("login", {"token": "/access_token"}, {"access_token": "hidden"})


def test_scenario_bind_create_read_cancel_and_restore(inventory, tmp_path):
    profile, endpoints, state = inventory
    store = store_at(tmp_path, profile)
    result = execute_scenario(plan(), endpoints, profile, store, "r")
    assert result["verdict"] == "PASS"
    assert state["posts"] == 1 and state["remaining"] == 10
    assert result["resources"]["after.seats"] == result["resources"]["before.seats"]
    assert len(result["traces"]) == 5
    # A recovery reuses durable step completions, never repeats the POST.
    repeated = execute_scenario(plan(), endpoints, profile, Store(tmp_path / "data"), "r")
    assert repeated["verdict"] == "PASS" and state["posts"] == 1


def test_setup_failure_blocks_action(inventory, tmp_path):
    profile, endpoints, state = inventory
    bad = ExecutionPlan(
        case_id="x",
        steps=[
            PlanStep(
                step_id="setup",
                role="setup",
                operation_id="readItem",
                request_template={"path": {"id": "missing"}},
            ),
            PlanStep(
                step_id="create",
                role="action",
                operation_id="createItem",
                depends_on=["setup"],
                request_template={"body": {"count": 1}},
            ),
        ],
    )
    result = execute_scenario(bad, endpoints, profile, store_at(tmp_path, profile), "r")
    assert result["verdict"] == "BLOCKED" and state["posts"] == 0


def test_crash_after_server_commit_cannot_duplicate_post(inventory, tmp_path, monkeypatch):
    profile, endpoints, state = inventory
    store = store_at(tmp_path, profile)
    append = store.append

    def crash(run_id, kind, identifier, payload):
        if (
            kind == "attempt"
            and identifier.endswith(".result")
            and payload["request"]["method"] == "POST"
        ):
            raise OSError("simulated worker crash after the server wrote")
        return append(run_id, kind, identifier, payload)

    monkeypatch.setattr(store, "append", crash)
    with pytest.raises(OSError):
        execute_scenario(plan(), endpoints, profile, store, "r")
    assert state["posts"] == 1
    recovered = execute_scenario(plan(), endpoints, profile, Store(tmp_path / "data"), "r")
    assert recovered["verdict"] == "ERROR" and state["posts"] == 1
    assert "delivery_unknown" in " ".join(recovered["reasons"])


def test_cancel_between_steps_keeps_trace_and_does_not_continue(inventory, tmp_path):
    profile, endpoints, state = inventory
    result = execute_scenario(
        plan(),
        endpoints,
        profile,
        store_at(tmp_path, profile),
        "r",
        cancelled=lambda: state["posts"] > 0,
    )
    assert result["cancelled"] and state["posts"] == 1 and state["deletes"] == 0
    assert len(result["traces"]) == 2


def test_write_profile_must_be_explicitly_allowed(inventory, tmp_path):
    profile, endpoints, state = inventory
    profile.allow_writes = False
    result = execute_scenario(plan(), endpoints, profile, store_at(tmp_path, profile), "r")
    assert result["verdict"] == "BLOCKED" and state["posts"] == 0


def test_guards_are_intent_aware(inventory, tmp_path):
    profile, endpoints, state = inventory
    valid = plan()
    valid.guards = [{"before_step": "create", "left": "before.seats", "op": "ge", "right": 100}]
    store = store_at(tmp_path, profile)
    assert execute_scenario(valid, endpoints, profile, store, "r")["verdict"] == "BLOCKED"
    assert state["posts"] == 0
    store.save_run(RunManifest(run_id="negative", spec_digest="x", base_url=profile.base_url))
    valid.intent = "invalid"
    assert execute_scenario(valid, endpoints, profile, store, "negative")["verdict"] == "PASS"
    assert state["posts"] == 1


def test_cleanup_failure_does_not_replace_primary_verdict(inventory, tmp_path):
    profile, endpoints, _ = inventory
    scenario = plan()
    scenario.steps.append(PlanStep(step_id="cleanup", role="cleanup", operation_id="missing"))
    result = execute_scenario(scenario, endpoints, profile, store_at(tmp_path, profile), "r")
    assert result["verdict"] == "PASS"
    assert any("Cleanup" in reason for reason in result["reasons"])


def test_capture_error_after_http_is_not_reported_as_missing_setup(inventory, tmp_path):
    profile, endpoints, state = inventory
    scenario = ExecutionPlan(
        case_id="capture-error",
        steps=[
            PlanStep(
                step_id="create",
                role="action",
                operation_id="createItem",
                request_template={"body": {"count": 1}},
                capture={"id": "/absent"},
            )
        ],
    )
    result = execute_scenario(scenario, endpoints, profile, store_at(tmp_path, profile), "r")
    assert result["verdict"] == "ERROR" and state["posts"] == 1
    assert result["traces"][0]["response"]["status"] == 201
