"""B5: Schemathesis on the correct QAirline (several seeds) and on each faulty version.

  export SCHEMATHESIS=/path/to/venv/bin/schemathesis   # pip install schemathesis==4.36.5
  PYTHONPATH=. python ../experiments/evaluation/schemathesis_arm.py [--patches DIR]

It already warns about the correct API, and a single control seed often shows a warning the other
seeds do not. So a fault counts as detected only when the same warning, never seen on the correct
API, appears for the same operation with both seeds. It cannot reset data
between requests and has no limit on the total number of requests, so the number is reported.
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from execute import PILOT, patched_backend  # noqa: E402
from faults import FAULTS, MUTANTS  # noqa: E402
from names import CLOCK, DATA, SPEC  # noqa: E402
from record import run  # noqa: E402

CONTROL_SEEDS, FAULT_SEEDS = range(1, 7), (1, 2)
SECONDS = 40


def once(job):
    variant, patch, seed = job
    for name in ("PILOT_FAULT", "NODE_OPTIONS"):
        os.environ.pop(name, None)
    if variant in FAULTS and variant not in MUTANTS:
        os.environ["PILOT_FAULT"] = variant
        os.environ["NODE_OPTIONS"] = f"--require {PILOT}/extra-faults.cjs"
    from app.adapters.qairline.environment import IsolatedQAirline

    clean = {
        k: v
        for k, v in os.environ.items()
        if k not in ("NODE_OPTIONS", "PILOT_FAULT") and not k.startswith("APITEST")
    }
    with tempfile.TemporaryDirectory() as folder:
        options = {"mutant": variant if variant in MUTANTS else None}
        if patch:
            options["backend_source"] = (
                patched_backend(Path(patch), Path(folder)) / "QAirline/backend"
            )
        with IsolatedQAirline(Path(folder), CLOCK, **options) as api:
            command = [os.environ["SCHEMATHESIS"], "run", str(SPEC)]
            command += ["--url", api.manifest["base_url"], "--checks", "all"]
            command += ["--max-time", str(SECONDS), "--seed", str(seed), "--no-color"]
            command += ["--continue-on-failure", "--exclude-path-regex", "scheduler"]
            command += ["--report", "json", "--report-dir", folder + "/report"]
            subprocess.run(command, capture_output=True, env=clean, timeout=180, cwd=folder)
        saved = next(Path(folder, "report").glob("*.json")).read_text()
        kept = DATA / "logs/schemathesis"
        kept.mkdir(parents=True, exist_ok=True)
        (kept / f"{variant}-{seed}.json").write_text(saved)
        report = json.loads(saved)
    warnings = sorted({f"{f['title']} | {o}" for f in report["failures"] for o in f["operations"]})
    return variant, seed, warnings, report["test_cases"]["generated"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--patches")
    args = parser.parse_args()
    started = time.monotonic()
    patches = (
        {p.stem: str(p) for p in sorted(Path(args.patches).glob("*.patch"))} if args.patches else {}
    )
    variants = list(patches or FAULTS)
    jobs = [("control", None, s) for s in CONTROL_SEEDS]
    jobs += [(v, patches.get(v), s) for v in variants for s in FAULT_SEEDS]
    with ProcessPoolExecutor(int(os.getenv("WORKERS", "4")), max_tasks_per_child=1) as pool:
        rows = list(pool.map(once, jobs))
    control = [set(w) for v, _, w, _ in rows if v == "control"]
    known = set().union(*control)
    # How often a control seed itself shows something the other seeds did not: the noise level.
    noise = [
        sorted(w - set().union(*(o for j, o in enumerate(control) if j != i)))
        for i, w in enumerate(control)
    ]
    result = {
        "arm": "schemathesis",
        "variants": variants,
        "seconds": SECONDS,
        "requests": [n for *_, n in rows],
        "control_warnings": sorted(known),
        "new_in_one_control_seed": noise,
        "rounds": {
            str(s): {
                v: sorted(set(w) - known) for v, seed, w, _ in rows if v != "control" and seed == s
            }
            for s in FAULT_SEEDS
        },
    }
    result["repeated"] = {
        v: sorted(set.intersection(*(set(r[v]) for r in result["rounds"].values())))
        for v in variants
    }
    folder = HERE / "results" / ("sealed" if patches else "public")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "schemathesis.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    )
    for seed, found in result["rounds"].items():
        print(seed, sum(map(bool, found.values())), "/", len(variants))
    print("both seeds", sum(map(bool, result["repeated"].values())), "/", len(variants))
    print("noise", list(map(len, noise)), f"{time.monotonic() - started:.0f}s")


if __name__ == "__main__":
    with run("schemathesis", version="4.36.5"):
        main()
