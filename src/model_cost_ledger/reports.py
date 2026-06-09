from __future__ import annotations

import csv
import io
import json
from typing import Dict, Iterable, List, Mapping, Sequence
from xml.etree import ElementTree as ET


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
    if fmt == "junit":
        return render_junit(report)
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


def render_junit(report: Mapping[str, object]) -> str:
    summary = _as_mapping(report.get("summary", {}))
    anomalies = _as_list(report.get("anomalies", []))
    budget_breaches = _as_list(report.get("budget_breaches", []))
    failures = len(anomalies) + len(budget_breaches)
    tests = max(1, failures)
    suite = ET.Element(
        "testsuite",
        {
            "name": "model-cost-ledger",
            "tests": str(tests),
            "failures": str(failures),
            "errors": "0",
            "skipped": "0",
        },
    )
    properties = ET.SubElement(suite, "properties")
    for key, value in summary.items():
        ET.SubElement(properties, "property", {"name": str(key), "value": _junit_value(value)})

    if not failures:
        ET.SubElement(
            suite,
            "testcase",
            {
                "classname": "model_cost_ledger.summary",
                "name": "budget-and-anomaly-check",
                "time": "0",
            },
        )
    for index, breach in enumerate(budget_breaches, start=1):
        item = _as_mapping(breach)
        testcase = ET.SubElement(
            suite,
            "testcase",
            {
                "classname": "model_cost_ledger.budget",
                "name": str(item.get("name") or f"budget-breach-{index}"),
                "time": "0",
            },
        )
        _add_properties(testcase, item)
        failure = ET.SubElement(
            testcase,
            "failure",
            {
                "type": "budget_breach",
                "message": _budget_breach_message(item),
            },
        )
        failure.text = _mapping_text(item)
    for index, anomaly in enumerate(anomalies, start=1):
        item = _as_mapping(anomaly)
        testcase = ET.SubElement(
            suite,
            "testcase",
            {
                "classname": "model_cost_ledger.anomaly",
                "name": _anomaly_name(item, index),
                "time": "0",
            },
        )
        _add_properties(testcase, item)
        failure = ET.SubElement(
            testcase,
            "failure",
            {
                "type": "cost_anomaly",
                "message": _anomaly_message(item),
            },
        )
        failure.text = _mapping_text(item)
    return "<?xml version=\"1.0\" encoding=\"utf-8\"?>\n" + ET.tostring(suite, encoding="unicode") + "\n"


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


def _as_mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _as_list(value: object) -> List[object]:
    return value if isinstance(value, list) else []


def _add_properties(testcase: ET.Element, item: Mapping[str, object]) -> None:
    properties = ET.SubElement(testcase, "properties")
    for key, value in item.items():
        ET.SubElement(properties, "property", {"name": str(key), "value": _junit_value(value)})


def _budget_breach_message(item: Mapping[str, object]) -> str:
    currency = item.get("currency", "")
    return "{name} over by {over_by} {currency}".format(
        name=item.get("name", "budget"),
        over_by=_junit_value(item.get("over_by", "")),
        currency=currency,
    ).strip()


def _anomaly_name(item: Mapping[str, object], index: int) -> str:
    parts = [str(item.get(field, "")) for field in ("provider", "model", "team", "project", "month")]
    name = ".".join(part for part in parts if part)
    return name or f"anomaly-{index}"


def _anomaly_message(item: Mapping[str, object]) -> str:
    reasons = item.get("reasons", [])
    if isinstance(reasons, list):
        reason_text = ", ".join(str(reason) for reason in reasons)
    else:
        reason_text = str(reasons)
    return reason_text or "cost anomaly"


def _mapping_text(item: Mapping[str, object]) -> str:
    return "\n".join(f"{key}: {_junit_value(value)}" for key, value in item.items())


def _junit_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True)
    if isinstance(value, float):
        return f"{value:.8g}"
    return str(value)
