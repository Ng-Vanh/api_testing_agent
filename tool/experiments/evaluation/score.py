"""Turn saved runs and human labels into the numbers for RQ1-RQ4. Sends nothing, calls no model.

  python ../experiments/evaluation/score.py [public|sealed]

RQ1 and RQ4 need no labels. False alarms, RQ2 and RQ3 need labels/nhan-chot.csv (columns `ma` and
`loi_that` with co, khong or khong_ro). Without that file those parts say so instead of guessing.
"""

import csv
import json
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUDGETS = (100, 200, 400, 800)
DRAWS = 4000
ANSWERS = {"co": True, "khong": False, "khong_ro": None}


def interval(values, rng, statistic=statistics.fmean):
    """95% percentile bootstrap over the given units."""
    if not values:
        return None
    draws = sorted(statistic(rng.choices(values, k=len(values))) for _ in range(DRAWS))
    return [round(draws[int(DRAWS * 0.025)], 3), round(draws[int(DRAWS * 0.975) - 1], 3)]


def sign_flip(differences, rng):
    """Two-sided permutation test for paired differences."""
    observed = abs(sum(differences))
    moved = [d for d in differences if d]
    if not moved:
        return 1.0
    hits = sum(
        abs(sum(d if rng.random() < 0.5 else -d for d in moved)) >= observed - 1e-9
        for _ in range(DRAWS)
    )
    return round((hits + 1) / (DRAWS + 1), 4)


# RQ1


def detected(tests, budget=None):
    """Faults found by the tests that fit in the budget, in the order of the suite."""
    found, spent = set(), 0
    for test in tests:
        spent += test["requests"]
        if budget is not None and spent > budget:
            break
        found |= set(test["detects"])
    return found


def rates(rounds, variants, budget=None):
    """{fault: share of rounds that find it}."""
    sets = [detected(r["tests"], budget) for r in rounds]
    return {v: sum(v in s for s in sets) / len(sets) for v in variants}


def gap_at(ours, theirs, variants, budget, rng):
    """The same comparison when both arms may send only `budget` requests."""
    first, second = rates(ours, variants, budget), rates(theirs, variants, budget)
    gaps = [first[v] - second[v] for v in variants]
    return {
        "mean": round(statistics.fmean(gaps), 3),
        "ci": interval(gaps, rng),
        "p": sign_flip(gaps, rng),
    }


def effectiveness(arms, variants, categories, reference="rules", rng=None):
    rng = rng or random.Random(0)
    result = {}
    for name, rounds in arms.items():
        by_fault = rates(rounds, variants)
        result[name] = {
            "rounds": len(rounds),
            "tests": statistics.fmean(len(r["tests"]) for r in rounds),
            "requests": statistics.fmean(sum(t["requests"] for t in r["tests"]) for r in rounds),
            "detection": round(statistics.fmean(by_fault.values()), 3),
            "detection_ci": interval(list(by_fault.values()), rng),
            "at_budget": {
                b: round(statistics.fmean(rates(rounds, variants, b).values()), 3) for b in BUDGETS
            },
            "by_category": {
                c: round(statistics.fmean(by_fault[v] for v in variants if categories[v] == c), 3)
                for c in sorted({categories[v] for v in variants})
            },
            "disagreements": statistics.fmean(
                sum(t["outcome"] == "conflict" for t in r["tests"]) for r in rounds
            ),
        }
    if "proposed" in arms:
        ours = rates(arms["proposed"], variants)
        for name, rounds in arms.items():
            if name == "proposed":
                continue
            theirs = rates(rounds, variants)
            gaps = [ours[v] - theirs[v] for v in variants]
            result[name]["proposed_minus_this"] = {
                "mean": round(statistics.fmean(gaps), 3),
                "ci": interval(gaps, rng),
                "p": sign_flip(gaps, rng),
                "at_budget": {
                    b: gap_at(arms["proposed"], rounds, variants, b, rng) for b in BUDGETS
                },
                "only_proposed": sorted(v for v in variants if ours[v] > 0 and not theirs[v]),
                "only_this": sorted(v for v in variants if theirs[v] > 0 and not ours[v]),
            }
    return result


# Labels


def read_labels(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = {r["ma"].strip(): r["loi_that"].strip().lower() for r in csv.DictReader(stream)}
    unknown = {code: value for code, value in rows.items() if value not in ANSWERS}
    if unknown:
        raise ValueError(f"loi_that phải là co, khong hoặc khong_ro: {unknown}")
    return {code: ANSWERS[value] for code, value in rows.items()}


def kappa(first, second):
    codes = sorted(first.keys() & second.keys())
    agree = sum(first[c] == second[c] for c in codes) / len(codes)
    chance = sum(
        sum(x[c] is v for c in codes) / len(codes) * sum(y[c] is v for c in codes) / len(codes)
        for v in ANSWERS.values()
        for x, y in [(first, second)]
    )
    return {
        "rows": len(codes),
        "agreement": round(agree, 3),
        "kappa": 1.0 if chance == 1 else round((agree - chance) / (1 - chance), 3),
    }


def alarms(arms, conflicts, labels):
    """Of the disagreements an arm reports on the correct system, how many are real defects."""
    owner = {m: code for code, g in conflicts.items() for m in g["members"]}
    result = {}
    for name, rounds in arms.items():
        counts = {"real": 0, "false": 0, "unclear": 0, "unlabelled": 0}
        for test in (t for r in rounds for t in r["tests"] if t["outcome"] == "conflict"):
            code = owner.get(test["key"])
            kind = (
                "unlabelled"
                if code not in labels
                else {True: "real", False: "false", None: "unclear"}[labels[code]]
            )
            counts[kind] += 1
        judged = counts["real"] + counts["false"]
        result[name] = counts | {
            "false_share": round(counts["false"] / judged, 3) if judged else None
        }
    return result


# RQ2


def policies(questions, labels, judged):
    """Each policy reports some disagreements by itself and asks a person about others.

    A person is taken to answer what the final label says, so asking everything is the ceiling.
    """

    def outcome(report, ask):
        settled = [c for c in questions if labels.get(c) is not None]
        kept = [c for c in settled if labels[c] and (report(c) or ask(c))]
        wrong = [c for c in settled if not labels[c] and report(c)]
        return {
            "real_kept": len(kept),
            "real_total": sum(labels[c] for c in settled),
            "false_reported": len(wrong),
            "questions": sum(bool(ask(c)) for c in questions),
        }

    def explicit(code):
        return questions[code]["level"] == "explicit"

    return {
        "drop_all": outcome(lambda c: False, lambda c: False),
        "report_all": outcome(lambda c: True, lambda c: False),
        "model_decides": outcome(lambda c: judged.get(c) == "defect", lambda c: False),
        "ask_all": outcome(lambda c: False, lambda c: True),
        "by_evidence": outcome(explicit, lambda c: not explicit(c)),
    }


def found_without_asking(rounds):
    """Of the faults a round finds, how many show up in a rule that quotes the contract.

    Needs no labels: a rule that agreed with the correct system and disagrees with the faulty one
    has found a real defect.
    """
    rows = []
    for item in rounds:
        explicit = {v for t in item["tests"] if t["level"] == "explicit" for v in t["detects"]}
        rows.append(
            {
                "round": item["round"],
                "found": len(detected(item["tests"])),
                "by_explicit": len(explicit),
            }
        )
    return rows


def level_table(questions, labels):
    table = {}
    for code, group in questions.items():
        row = table.setdefault(group["level"], {"real": 0, "false": 0, "unclear": 0})
        row[{True: "real", False: "false", None: "unclear"}[labels.get(code)]] += 1
    return table


# RQ3


def ordering(questions, labels):
    """Defects confirmed after N answers: in the proposed order, and expected in random order."""
    order = sorted(
        questions, key=lambda c: (questions[c]["rank"], not questions[c]["server_error"], c)
    )
    real = [labels.get(c) is True for c in order]
    total, size = sum(real), len(real)
    return {
        str(n): {
            "proposed": sum(real[:n]),
            "random": round(n * total / size, 2),
            "best_possible": min(n, total),
        }
        for n in (5, 10, 15, 20, 30, 40)
        if n <= size
    }


# RQ4


def gate3(rounds):
    """What dropping tests that notice nothing saves, and whether it loses a detection."""
    rows = []
    for item in rounds:
        agreeing = [
            t for t in item["tests"] if t["kind"] == "obligation" and t["outcome"] == "consistent"
        ]
        blind = [t for t in agreeing if t["sensitivity"] == "vacuous"]
        kept = [t for t in item["tests"] if t not in blind]
        rows.append(
            {
                "round": item["round"],
                "agreeing_sequences": len(agreeing),
                "vacuous": len(blind),
                "status_only": sum(t["sensitivity"] == "status_only" for t in agreeing),
                "faults_lost": sorted(detected(item["tests"]) - detected(kept)),
            }
        )
    return rows


def load(scope):
    folder = HERE / "results" / scope
    arms = {}
    for path in sorted(folder.glob("*-*.json")):
        item = json.loads(path.read_text())
        arms.setdefault(item["arm"], []).append(item)
    for rounds in arms.values():
        rounds.sort(key=lambda r: r["round"])
    if not arms:
        raise SystemExit(f"Chưa có kết quả nào trong {folder}")
    variants = {tuple(r["variants"]) for rounds in arms.values() for r in rounds}
    if len(variants) != 1:
        raise SystemExit("Các nhánh chưa chạy trên cùng một bộ lỗi; hãy chạy lại run.py arms")
    return arms, list(variants.pop())


def main(scope):
    from faults import FAULTS

    arms, variants = load(scope)
    categories = {v: FAULTS[v].category if v in FAULTS else "sealed" for v in variants}
    result = {
        "note": "Development data; not a conclusion." if scope == "public" else "Sealed faults.",
        "faults": len(variants),
        "rq1": effectiveness(arms, variants, categories),
        "rq2_on_faults": found_without_asking(arms.get("proposed", [])),
        "rq4": gate3(arms.get("proposed", [])),
    }
    tool = HERE / "results" / scope / "schemathesis.json"
    if tool.exists():
        found = json.loads(tool.read_text())
        shares = [float(bool(found["repeated"][v])) for v in found["variants"]]
        result["rq1"]["schemathesis"] = {
            "rounds": len(found["rounds"]),
            "requests": statistics.fmean(found["requests"]),
            "detection": round(statistics.fmean(shares), 3),
            "detection_ci": interval(shares, random.Random(0)),
        }
    final = HERE / "labels/nhan-chot.csv"
    conflicts_file = HERE / "conflicts.json"
    if final.exists() and conflicts_file.exists():
        labels, conflicts = read_labels(final), json.loads(conflicts_file.read_text())
        judge = HERE / "judge.json"
        judged = json.loads(judge.read_text())["verdicts"] if judge.exists() else {}
        from conflicts import questions

        ours = questions(conflicts)
        result["alarms"] = alarms(arms, conflicts, labels)
        result["rq2"] = {
            "policies": policies(ours, labels, judged),
            "levels": level_table(ours, labels),
        }
        result["rq3"] = ordering(ours, labels)
        pair = [HERE / f"labels/nhan-{n}.csv" for n in (1, 2)]
        if all(p.exists() for p in pair):
            result["labelling"] = kappa(*map(read_labels, pair))
    else:
        result["labels"] = "Chưa có labels/nhan-chot.csv: chưa tính báo nhầm, RQ2 và RQ3."
    (HERE / "results" / scope / "score.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n"
    )
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main(sys.argv[1] if len(sys.argv) > 1 else "public")
