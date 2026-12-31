"""Collect every disagreement with the correct QAirline and prepare a sheet for two labellers.

  PYTHONPATH=. python ../experiments/evaluation/conflicts.py proposed:1-2 direct:1 rules original

Run `run.py arms` for the same arms first. The sheet hides which arm and which evidence level a
row comes from, because RQ2 asks whether that level is informative. conflicts.json keeps the link.
Labels are not in this repository until the labellers hand them in; score.py reads them then.
"""

import csv
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from execute import Results, key  # noqa: E402
from run import expand  # noqa: E402
from suites import spec, suite  # noqa: E402

CONFLICTS = HERE / "conflicts.json"
SHEET = HERE / "phieu-gan-nhan-mau-thuan.csv"
SAMPLE = 42
COLUMNS = ["ma", "api", "mo_ta", "cac_buoc", "mong_doi_va_thuc_te", "loi_that", "can_cu", "ghi_chu"]


def show(value):
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= 300 else text[:300] + "…"


def describe_steps(test, paths):
    doc = test["doc"]
    steps = (
        [{"id": "1", **{k: doc[k] for k in ("operation_id", "request")}}]
        if test["kind"] == "case"
        else doc["steps"]
    )
    lines = []
    for step in steps:
        request = {k: v for k, v in step["request"].items() if v not in ({}, None)}
        lines.append(f"{step['id']}. {paths[step['operation_id']]} {show(request)}")
    return "\n".join(lines)


def describe_checks(violated):
    return "\n".join(
        f"{v['kind']}: mong đợi {v['expected'] or 'đúng schema trong spec'}; thực tế {v['actual']}"
        for v in violated
    )


def grouped(names):
    """[{members, operation, level, ...}] for the disagreements of the given arms."""
    from app.obligations.model import Obligation
    from app.obligations.triage import triage

    endpoints, control = spec(), Results().of("control")
    sequences, singles, arms = {}, {}, {}
    for arm, number in expand(names):
        for test in suite(arm, number):
            identity = key(test)
            arms.setdefault(identity, set()).add(arm)
            if control[identity]["outcome"] == "conflict":
                (sequences if test["kind"] == "obligation" else singles)[identity] = test
    items = [
        (Obligation.model_validate({**t["doc"], "id": k}), control[k]["trial"])
        for k, t in sequences.items()
    ]
    groups, _ = triage(items, endpoints)
    result = [
        {
            "operation": g.operation_id,
            "level": g.level,
            "rank": g.rank,
            "server_error": g.server_error,
            "members": g.members,
            "test": sequences[g.members[0]],
        }
        for g in groups
    ]
    alike = {}
    for identity, test in singles.items():
        violated = control[identity]["violated"]
        # The same operation answering the same wrong way is one question.
        reason = [(v["kind"], v["expected"], v["actual"]) for v in violated]
        alike.setdefault((test["doc"]["operation_id"], json.dumps(reason)), []).append(identity)
    result += [
        {
            "operation": operation,
            "level": "rule",
            "rank": 9,
            "server_error": False,
            "members": members,
            "test": singles[members[0]],
        }
        for (operation, _), members in sorted(alike.items())
    ]
    for group in result:
        group["arms"] = sorted(set().union(*(arms[m] for m in group["members"])))
    return result


def questions(conflicts):
    """The disagreements RQ2 is about: sequences of the proposed method."""
    return {c: g for c, g in conflicts.items() if "proposed" in g["arms"] and g["rank"] <= 3}


def chosen(codes):
    """Rows people are asked to label: all of RQ2, and a random sample of the rest.

    The sample is enough to estimate how often the other arms raise a false alarm.
    """
    needed = set(questions(codes))
    others = sorted(set(codes) - needed)
    return sorted(needed | set(random.Random(2027).sample(others, min(SAMPLE, len(others)))))


def main(names):
    paths = {e.operation_id: f"{e.method} {e.path}" for e in spec()}
    control = Results().of("control")
    groups = grouped(names)
    # Codes already given to labellers keep their meaning when more rounds are added.
    before = json.loads(CONFLICTS.read_text()) if CONFLICTS.exists() else {}
    owner = {m: code for code, g in before.items() for m in g["members"]}
    fresh = [g for g in groups if not any(m in owner for m in g["members"])]
    known = [g for g in groups if g not in fresh]
    random.Random(2027).shuffle(fresh)
    codes, table = dict(before), {}
    for group in known:
        code = next(owner[m] for m in group["members"] if m in owner)
        merged = sorted(set(codes[code]["members"]) | set(group["members"]))
        arms = sorted(set(codes[code]["arms"]) | set(group["arms"]))
        codes[code] = codes[code] | {"members": merged, "arms": arms}
    for number, group in enumerate(fresh, len(before) + 1):
        code = f"M{number:03d}"
        test = group.pop("test")
        table[code] = {
            "ma": code,
            "api": paths[group["operation"]],
            "mo_ta": test["doc"].get("title") or test.get("title", ""),
            "cac_buoc": describe_steps(test, paths),
            "mong_doi_va_thuc_te": describe_checks(control[key(test)]["violated"]),
        }
        codes[code] = group | {"row": table[code]}
    CONFLICTS.write_text(json.dumps(codes, ensure_ascii=False, indent=1) + "\n")
    with SHEET.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, COLUMNS)
        writer.writeheader()
        writer.writerows(codes[c]["row"] for c in chosen(codes))
    print(
        f"{len(chosen(codes))} of {len(codes)} rows on the sheet, {len(fresh)} new; members {sum(len(g['members']) for g in codes.values())}"
    )


if __name__ == "__main__":
    main(sys.argv[1:])
