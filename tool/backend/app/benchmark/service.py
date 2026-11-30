import hashlib
import json
import re
from pathlib import Path

from app.engine.reporting import read_report
from app.engine.spec import analyze

from .catalog import load_catalog
from .evaluator import evaluate


def evaluate_run(
    directory, run_id, *, spec_path, catalog_root, observations=None, faults=(), scope="core"
):
    report = read_report(Path(directory), run_id)
    if hashlib.sha256(Path(spec_path).read_bytes()).hexdigest() != report["run"]["spec_digest"]:
        raise ValueError("Evaluation spec differs from immutable run specification")
    catalog = load_catalog(catalog_root, scope)
    result = evaluate(
        report,
        catalog,
        endpoints=analyze(Path(spec_path)),
        observations=observations,
        faults=faults,
    )
    result["catalog_digest"] = hashlib.sha256(
        json.dumps(catalog, sort_keys=True).encode()
    ).hexdigest()
    result["report_sha256"] = hashlib.sha256(
        json.dumps(report, sort_keys=True).encode()
    ).hexdigest()
    content = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2)
    digest = hashlib.sha256(content.encode()).hexdigest()
    folder = Path(directory) / "evaluations" / run_id
    folder.mkdir(parents=True, exist_ok=True)
    artifact = folder / f"{digest}.json"
    if not artifact.exists():
        with artifact.open("x", encoding="utf-8") as stream:
            stream.write(content)
    elif artifact.read_text() != content:
        raise ValueError("Evaluation artifact is corrupt")
    temporary = folder / "latest.tmp"
    temporary.write_text(json.dumps({"artifact": artifact.name, "sha256": digest}))
    temporary.replace(folder / "latest.json")
    return result


def latest_evaluation(directory, run_id):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", run_id):
        raise ValueError("Invalid run ID")
    folder = Path(directory) / "evaluations" / run_id
    marker = json.loads((folder / "latest.json").read_text())
    if not re.fullmatch(r"[a-f0-9]{64}", marker.get("sha256", "")):
        raise ValueError("Invalid evaluation digest")
    if marker["artifact"] != marker["sha256"] + ".json":
        raise ValueError("Invalid evaluation artifact")
    data = (folder / marker["artifact"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != marker["sha256"]:
        raise ValueError("Evaluation integrity check failed")
    return json.loads(data)
