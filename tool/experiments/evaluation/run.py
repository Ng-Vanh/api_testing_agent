"""Run arms on the correct QAirline and on its faulty versions.

From tool/backend, with PYTHONPATH=. :
  python ../experiments/evaluation/run.py references            check that every fault is real
  python ../experiments/evaluation/run.py arms rules original   run suites on the public faults
  python ../experiments/evaluation/run.py arms direct:1 proposed:1 random:1-10
  python ../experiments/evaluation/run.py arms ... --patches DIR   use sealed patches instead

No command here calls a model. WORKERS sets the number of environments (default 6).
"""

import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from execute import Results, digest, key, outcomes, size  # noqa: E402
from faults import FAULTS  # noqa: E402
from record import run  # noqa: E402
from suites import suite  # noqa: E402

RESULTS = HERE / "results"


def expand(names):
    """`direct:1-3` means rounds 1, 2 and 3 of that arm."""
    for name in names:
        arm, _, rounds = name.partition(":")
        first, _, last = (rounds or "1").partition("-")
        for number in range(int(first), int(last or first) + 1):
            yield arm, number


def references():
    tests = {
        name: {"kind": "obligation", "id": name, "doc": fault.reference(name)}
        for name, fault in FAULTS.items()
    }
    results = Results()
    results.run({"control": list(tests.values())})
    results.run({name: [test] for name, test in tests.items()})
    rows = {}
    for name, test in tests.items():
        rows[name] = {
            "category": FAULTS[name].category,
            "operation": FAULTS[name].operation,
            "violates": FAULTS[name].violates,
            "control": results.of("control")[key(test)]["outcome"],
            "faulty": results.of(name)[key(test)]["outcome"],
        }
    bad = {
        n: r | {"why": results.of("control")[key(tests[n])]["reason"]}
        for n, r in rows.items()
        if (r["control"], r["faulty"]) != ("consistent", "conflict")
    }
    (HERE / "faults.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({"faults": len(rows), "not proven": bad}, ensure_ascii=False, indent=1))
    return not bad


def arms(names, patches):
    """Write one compact file per arm and round: enough for score.py, with no raw traces."""
    variants = list(patches or FAULTS)
    chosen = {(arm, n): suite(arm, n) for arm, n in expand(names)}
    results = Results(patches)
    union = list({key(t): t for tests in chosen.values() for t in tests}.values())
    results.evaluate(union, variants)
    folder = RESULTS / ("sealed" if patches else "public")
    folder.mkdir(parents=True, exist_ok=True)
    for (arm, number), tests in chosen.items():
        control = results.of("control")
        rows = []
        for test in tests:
            found = control[key(test)]
            rows.append(
                {
                    "id": test["id"],
                    "key": key(test),
                    "kind": test["kind"],
                    "level": test["doc"].get("evidence", {}).get("level"),
                    "requests": size(test),
                    "outcome": found["outcome"],
                    "sensitivity": found.get("sensitivity"),
                    "detects": [v for v in variants if results.detects(test, v)],
                }
            )
        document = {"arm": arm, "round": number, "variants": variants, "tests": rows}
        (folder / f"{arm}-{number}.json").write_text(
            json.dumps(document, ensure_ascii=False, indent=1) + "\n"
        )
        caught = {v for r in rows for v in r["detects"]}
        print(
            f"{arm}:{number}  tests {len(tests)}  requests {sum(map(size, tests))}  "
            f"{outcomes(results, tests)}  faults {len(caught)}/{len(variants)}",
            flush=True,
        )


def sealed(folder):
    found = {p.stem: p for p in sorted(Path(folder).glob("*.patch"))}
    if not found:
        raise SystemExit(f"No .patch file in {folder}")
    return found


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["references", "arms"])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--patches", help="folder with sealed H01.patch, H02.patch, ...")
    args = parser.parse_args()
    started = time.monotonic()
    patches = sealed(args.patches) if args.patches else None
    with run(f"run {args.command}") as record:
        if patches:
            record["patches_sha256"] = {n: digest(p.read_text()) for n, p in patches.items()}
        ok = True
        if args.command == "references":
            ok = references()
        else:
            arms(args.names, patches)
    print(f"{time.monotonic() - started:.0f}s")
    sys.exit(not ok)
