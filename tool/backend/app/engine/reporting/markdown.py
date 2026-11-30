import html


def cell(value):
    return html.escape(str(value)).replace("|", "\\|").replace("\n", " ").replace("`", "'")


def render_markdown(report):
    lines = [
        "# API Testing Report",
        "",
        f"Run: `{cell(report['run']['run_id'])}`",
        "",
        f"Verdict: **{cell(report['verdict'])}** · seed {report['run']['seed']}",
        "",
        "Coverage is runtime evidence, not benchmark accuracy. UNKNOWN is not a confirmed defect.",
        "",
        "| Dimension | Generated | Executed | Verified | Total |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, values in report.get("metrics", {}).get("coverage_by_dimension", {}).items():
        lines.append(
            f"| {cell(name)} | {values['generated']} | {values['executed']} | {values['verified']} | {values['denominator']} |"
        )
    lines.extend(
        [
            "",
            "## Cases",
            "",
            "| Case | Operation | Intent | Verdict | Reason |",
            "|---|---|---|---|---|",
        ]
    )
    for case in report.get("cases", []):
        lines.append(
            "| "
            + " | ".join(
                cell(value)
                for value in (
                    case["case_id"],
                    case["operation_id"],
                    case["intent"],
                    case.get("verdict", "SKIPPED"),
                    "; ".join(case.get("reasons", [])),
                )
            )
            + " |"
        )
    lines.extend(["", "## Defects", ""])
    for defect in report.get("defects", []):
        lines.extend(
            [
                f"- {cell(defect['defect_id'])}: {cell(defect['status'])} — {cell(defect['operation_id'])} / {cell(defect['check'])}",
                f"  Source: {cell(defect['oracle']['source'])}",
                f"  Replay: {cell(defect['replay_reason'])}",
            ]
        )
    lines.extend(
        [
            "",
            "## Evidence",
            "",
            "Request, response, assertion and oracle evidence are included in the adjacent JSON report.",
            "",
        ]
    )
    return "\n".join(lines)
