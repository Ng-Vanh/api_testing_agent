"""Optional owned-environment capability. The engine itself does not require a database."""

import json

from app.engine.reporting import read_report


def reset_function(directory, profile):
    """A callable that restores the seeded state, or None when the target cannot be reset.

    Only environments this tool created itself qualify; the adapter verifies ownership again.
    """
    identifier = profile.environment_id or ""
    if not profile.reset_available or not identifier.startswith("qairline-"):
        return None
    from app.adapters.qairline.environment import reset

    manifest = directory / "environments" / f"{identifier}.json"
    if not manifest.is_file():
        return None
    clock = json.loads(manifest.read_text(encoding="utf-8"))["seed"]["clock"]
    return lambda: reset(directory, identifier, clock)


def prepare_reset(manager, run_id, profile, payload):
    if not payload["suite"].get("reset_before_run"):
        return None
    # The worker already holds this environment's OS lock. Additional reset providers
    # can be registered here without coupling the HTTP engine to QAirline or MongoDB.
    if not profile.environment_id or not profile.environment_id.startswith("qairline-"):
        raise ValueError("No reset adapter for this environment")
    from app.adapters.qairline.environment import reset

    snapshots = [
        r for r in manager.store.records(run_id, "environment") if r.get("kind") == "reset"
    ]
    if not snapshots:
        if manager.store.records(run_id, "attempt"):
            raise ValueError("Cannot reset a run with prior HTTP attempts")
        environment = json.loads(
            (manager.directory / "environments" / f"{profile.environment_id}.json").read_text()
        )
        if profile.target_version != environment.get("source_digest"):
            raise ValueError("Target source version differs from queued profile")
        summary = reset(
            manager.directory,
            profile.environment_id,
            environment["seed"]["clock"],
            active_run_id=run_id,
            lock_held=True,
        )
        manager.store.append(
            run_id,
            "environment",
            "reset",
            {"kind": "reset", "target_version": profile.target_version, **summary},
        )
        snapshots = [summary]
    if not payload.get("replay_of"):
        return None
    source_id = payload["replay_of"]
    original = read_report(manager.directory, source_id)
    initial = next(
        r for r in manager.store.records(source_id, "environment") if r.get("kind") == "reset"
    )
    if initial["snapshot_digest"] != snapshots[0]["snapshot_digest"]:
        raise ValueError("Replay reset differs from original snapshot")
    return {
        "source_run_id": source_id,
        "defects": original["defects"],
        "initial_snapshot": initial["snapshot_digest"],
        "replay_snapshot": snapshots[0]["snapshot_digest"],
    }
