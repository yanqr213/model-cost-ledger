from __future__ import annotations

import csv
import io
import json
from typing import Dict, Iterable, List, Mapping, Sequence


METRIC_FIELDS = [
    "requests",
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "input_cost",
    "output_cost",
    "cached_cost",
    "total_cost",
    "currency",
]


def build_report(
    rows: List[Dict[str, object]],
    group_fields: Sequence[str],
    summary: Mapping[str, object],
    anomalies: List[Dict[str, object]],
    budget_breaches: List[Dict[str, object]],
) -> Dict[str, object]:
    return {
        "summary": _rounded_mapping(summary),
        "group_by": list(group_fields),
        "rows": [_rounded_mapping(row) for row in rows],
        "anomalies": [_rounded_mapping(item) for item in anomalies],
        "budget_breaches": [_rounded_mapping(item) for item in budget_breaches],
    }


def render_report(report: Mapping[str, object], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(report, indent=2, sort_keys=False) + "\n"
    if fmt == "csv":
        rows = report.get("rows", [])
        if not isinstance(rows, list):
            rows = []
        return render_csv(rows, report.get("group_by", []))
    if fmt == "markdown":
        return render_markdown(report)
    raise ValueError(f"unsupported report format: {fmt}")


def render_csv(rows: Iterable[Mapping[str, object]], group_fields: object) -> str:
    group_list = [str(item) for item in group_fields] if isinstance(group_fields, list) else []
    fieldnames = group_list + METRIC_FIELDS
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field, "") for field in fieldnames})
    return buffer.getvalue()


def render_markdown(report: Mapping[str, object]) -> str:
    summary = report["summary"]
    assert isinstance(summary, Mapping)
    rows = report["rows"]
    group_by = report["group_by"]
    anomalies = report["anomalies"]
    budget_breaches = report["budget_breaches"]
    assert isinstance(rows, list)
    assert isinstance(group_by, list)
    assert isinstance(anomalies, list)
    assert isinstance(budget_breaches, list)

    lines = [
        "# Model Cost Ledger Report",
        "",
        "## Summary",
        "",
        f"- Requests: {summary.get('requests', 0)}",
        f"- Input tokens: {summary.get('input_tokens', 0)}",
        f"- Output tokens: {summary.get('output_tokens', 0)}",
        f"- Cached tokens: {summary.get('cached_tokens', 0)}",
        f"- Total cost: {summary.get('total_cost', 0):.6f} {summary.get('currency', '')}",
        "",
        "## Breakdown",
        "",
    ]

    headers = [str(item) for item in group_by] + METRIC_FIELDS
    lines.extend(_markdown_table(headers, rows))
    lines.extend(["", "## Anomalies", ""])
    if anomalies:
        lines.extend(_markdown_table(["provider", "model", "team", "project", "month", "total_cost", "requests", "reasons"], anomalies))
    else:
        lines.append("No anomalies detected.")
    lines.extend(["", "## Budget Breaches", ""])
    if budget_breaches:
        lines.extend(_markdown_table(["name", "scope", "amount", "actual", "over_by", "currency", "records"], budget_breaches))
    else:
        lines.append("No budget breaches.")
    return "\n".join(lines).rstrip() + "\n"


def _markdown_table(headers: Sequence[str], rows: Iterable[Mapping[str, object]]) -> List[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_format_cell(row.get(header, "")) for header in headers) + " |")
    return lines


def _format_cell(value: object) -> str:
    if isinstance(value, float):
        return f"{value:.6f}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True)
    return str(value).replace("\n", " ")


def _rounded_mapping(row: Mapping[str, object]) -> Dict[str, object]:
    rounded: Dict[str, object] = {}
    for key, value in row.items():
        rounded[key] = round(value, 8) if isinstance(value, float) else value
    return rounded
