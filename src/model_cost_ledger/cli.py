from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, Sequence

from .anomalies import detect_anomalies
from .budgets import BudgetError, dump_sample_budget, evaluate_budgets, load_budget
from .ledger import aggregate, cost_records, parse_group_by, totals
from .prices import PriceError, dump_sample_prices, load_price_table
from .reports import build_report, render_report
from .usage import UsageError, inspect_usage, read_usage_files


EXIT_OK = 0
EXIT_ERROR = 1
EXIT_BUDGET_EXCEEDED = 2


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "init-prices":
            return command_init_prices(args)
        if args.command == "report":
            return command_report(args, budget_exit=False)
        if args.command == "check":
            return command_report(args, budget_exit=True)
        if args.command == "inspect":
            return command_inspect(args)
        parser.print_help(sys.stderr)
        return EXIT_ERROR
    except (UsageError, PriceError, BudgetError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="model-cost-ledger",
        description="Offline CLI for summarizing and auditing AI/LLM usage costs.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    report = subparsers.add_parser("report", help="calculate cost and write a report")
    add_report_arguments(report, require_budget=False)

    check = subparsers.add_parser("check", help="calculate cost and return exit code 2 on budget breach")
    add_report_arguments(check, require_budget=True)

    init_prices = subparsers.add_parser("init-prices", help="write an example JSON price table")
    init_prices.add_argument("--output", "-o", help="output file; defaults to stdout")
    init_prices.add_argument("--include-budget", action="store_true", help="also write an example budget file next to --output")

    inspect = subparsers.add_parser("inspect", help="inspect usage files and optional price coverage")
    inspect.add_argument("--usage", "-u", action="append", required=True, help="usage JSONL/CSV file; can be repeated")
    inspect.add_argument("--prices", "-p", help="optional JSON price table")
    inspect.add_argument("--format", choices=("json", "markdown"), default="markdown")
    return parser


def add_report_arguments(parser: argparse.ArgumentParser, require_budget: bool) -> None:
    parser.add_argument("--usage", "-u", action="append", required=True, help="usage JSONL/CSV file; can be repeated")
    parser.add_argument("--prices", "-p", required=True, help="JSON price table")
    parser.add_argument("--budget", "-b", required=require_budget, help="optional JSON budget file")
    parser.add_argument(
        "--group-by",
        default="team,project,month",
        help="comma-separated dimensions: provider,model,user,team,project,month",
    )
    parser.add_argument("--format", "-f", choices=("markdown", "json", "csv", "junit"), default="markdown")
    parser.add_argument("--output", "-o", help="write report to file instead of stdout")
    parser.add_argument("--anomaly-multiplier", type=float, default=3.0, help="standard-deviation multiplier for cost spikes")


def command_init_prices(args: argparse.Namespace) -> int:
    output = dump_sample_prices()
    if args.output:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(output, encoding="utf-8")
        if args.include_budget:
            budget_path = path.with_name("budget.json")
            budget_path.write_text(dump_sample_budget(), encoding="utf-8")
    else:
        print(output, end="")
        if args.include_budget:
            print(dump_sample_budget(), end="")
    return EXIT_OK


def command_report(args: argparse.Namespace, budget_exit: bool) -> int:
    records = read_usage_files(args.usage)
    prices = load_price_table(args.prices)
    group_fields = parse_group_by(args.group_by)
    costed = cost_records(records, prices)
    rows = aggregate(costed, group_fields)
    anomaly_multiplier = float(args.anomaly_multiplier)
    if anomaly_multiplier < 0:
        raise ValueError("anomaly-multiplier must be >= 0")
    anomalies = detect_anomalies(costed, anomaly_multiplier)
    breaches = []
    if args.budget:
        budget = load_budget(args.budget)
        breaches = evaluate_budgets(costed, budget)
    report = build_report(rows, group_fields, totals(costed), anomalies, breaches)
    write_output(render_report(report, args.format), args.output)
    if budget_exit and breaches:
        return EXIT_BUDGET_EXCEEDED
    return EXIT_OK


def command_inspect(args: argparse.Namespace) -> int:
    records = read_usage_files(args.usage)
    info = inspect_usage(records)
    if args.prices:
        prices = load_price_table(args.prices)
        missing = []
        for record in records:
            try:
                prices.match(record.provider, record.model)
            except PriceError:
                missing.append({"provider": record.provider, "model": record.model})
        info["price_currency"] = prices.currency
        info["missing_prices"] = sorted({json.dumps(item, sort_keys=True) for item in missing})
        info["missing_prices"] = [json.loads(item) for item in info["missing_prices"]]
    if args.format == "json":
        text = json.dumps(info, indent=2, sort_keys=False) + "\n"
    else:
        text = render_inspect_markdown(info)
    print(text, end="")
    return EXIT_OK


def render_inspect_markdown(info: dict) -> str:
    lines = [
        "# Usage Inspection",
        "",
        f"- Records: {info.get('records', 0)}",
        f"- Requests: {info.get('requests', 0)}",
        f"- Input tokens: {info.get('input_tokens', 0)}",
        f"- Output tokens: {info.get('output_tokens', 0)}",
        f"- Cached tokens: {info.get('cached_tokens', 0)}",
        f"- Providers: {', '.join(info.get('providers', [])) or '(none)'}",
        f"- Months: {', '.join(info.get('months', [])) or '(none)'}",
    ]
    if "missing_prices" in info:
        missing = info.get("missing_prices", [])
        lines.append(f"- Price currency: {info.get('price_currency')}")
        lines.append(f"- Missing price entries: {len(missing)}")
    return "\n".join(lines) + "\n"


def write_output(text: str, output: Optional[str]) -> None:
    if output:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    else:
        print(text, end="")
