import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from xml.etree import ElementTree as ET

from model_cost_ledger.anomalies import detect_anomalies
from model_cost_ledger.budgets import BudgetError, evaluate_budgets, validate_budget
from model_cost_ledger.cli import EXIT_BUDGET_EXCEEDED, EXIT_ERROR, EXIT_OK, main
from model_cost_ledger.ledger import cost_records
from model_cost_ledger.prices import parse_price_table
from model_cost_ledger.reports import build_report, render_report
from model_cost_ledger.usage import normalize_usage_row


class BudgetReportCliTests(unittest.TestCase):
    def make_prices(self):
        return parse_price_table({"currency": "USD", "prices": [{"provider": "p", "model": "m", "input_per_1m": 1, "output_per_1m": 1}]})

    def make_costed(self):
        records = [
            normalize_usage_row({"provider": "p", "model": "m", "input_tokens": 2_000_000, "team": "platform", "project": "demo", "timestamp": "2026-01-01"}),
            normalize_usage_row({"provider": "p", "model": "m", "output_tokens": 1_000_000, "team": "research", "project": "eval", "timestamp": "2026-02-01"}),
        ]
        return cost_records(records, self.make_prices())

    def test_budget_breach_detected(self):
        budget = {"limits": [{"name": "cap", "scope": {"team": "platform"}, "amount": 1.0}]}
        breaches = evaluate_budgets(self.make_costed(), budget)
        self.assertEqual(len(breaches), 1)
        self.assertEqual(breaches[0]["name"], "cap")

    def test_budget_no_breach_when_under_limit(self):
        budget = {"limits": [{"name": "cap", "scope": {"team": "platform"}, "amount": 5.0}]}
        self.assertEqual(evaluate_budgets(self.make_costed(), budget), [])

    def test_budget_validation_rejects_missing_limits(self):
        with self.assertRaises(BudgetError):
            validate_budget({})

    def test_anomaly_detects_zero_tokens(self):
        record = normalize_usage_row({"provider": "p", "model": "m", "team": "a"})
        anomalies = detect_anomalies(cost_records([record], self.make_prices()))
        self.assertEqual(anomalies[0]["reasons"], ["zero_tokens"])

    def test_render_json_report(self):
        report = build_report([], [], {"requests": 0, "total_cost": 0.0, "currency": "USD"}, [], [])
        text = render_report(report, "json")
        self.assertIn('"summary"', text)

    def test_render_csv_report(self):
        report = build_report(
            [{"team": "a", "requests": 1, "input_tokens": 1, "output_tokens": 0, "cached_tokens": 0, "total_cost": 0.1, "currency": "USD"}],
            ["team"],
            {"requests": 1, "total_cost": 0.1, "currency": "USD"},
            [],
            [],
        )
        text = render_report(report, "csv")
        self.assertTrue(text.startswith("team,requests"))
        self.assertIn("a,1", text)

    def test_render_markdown_report(self):
        report = build_report([], [], {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "total_cost": 0.0, "currency": "USD"}, [], [])
        text = render_report(report, "markdown")
        self.assertIn("# Model Cost Ledger Report", text)

    def test_render_junit_report_for_budget_breach_and_anomaly(self):
        report = build_report(
            [],
            [],
            {"requests": 1, "input_tokens": 1, "output_tokens": 0, "cached_tokens": 0, "total_cost": 2.0, "currency": "USD"},
            [{"provider": "p", "model": "m", "team": "platform", "project": "demo", "month": "2026-01", "reasons": ["cost_spike"]}],
            [{"name": "cap", "scope": {"team": "platform"}, "amount": 1.0, "actual": 2.0, "over_by": 1.0, "currency": "USD", "records": 1}],
        )
        suite = ET.fromstring(render_report(report, "junit"))
        self.assertEqual(suite.attrib["tests"], "2")
        self.assertEqual(suite.attrib["failures"], "2")
        self.assertIsNotNone(suite.find("./testcase[@classname='model_cost_ledger.budget']/failure"))
        self.assertIn("cost_spike", suite.find("./testcase[@classname='model_cost_ledger.anomaly']/failure").attrib["message"])

    def test_render_junit_report_has_summary_case_when_clean(self):
        report = build_report([], [], {"requests": 0, "total_cost": 0.0, "currency": "USD"}, [], [])
        suite = ET.fromstring(render_report(report, "junit"))
        self.assertEqual(suite.attrib["tests"], "1")
        self.assertEqual(suite.attrib["failures"], "0")
        self.assertIsNotNone(suite.find("./testcase[@name='budget-and-anomaly-check']"))

    def test_cli_report_stdout_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            usage, prices, _budget = self.write_files(Path(tmp))
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["report", "--usage", str(usage), "--prices", str(prices), "--format", "json"])
            self.assertEqual(code, EXIT_OK)
            self.assertIn('"rows"', out.getvalue())

    def test_cli_check_returns_budget_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            usage, prices, budget = self.write_files(Path(tmp), budget_amount=0.01)
            with redirect_stdout(io.StringIO()):
                code = main(["check", "--usage", str(usage), "--prices", str(prices), "--budget", str(budget)])
            self.assertEqual(code, EXIT_BUDGET_EXCEEDED)

    def test_cli_report_writes_junit_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            usage, prices, budget = self.write_files(root, budget_amount=0.01)
            output = root / "reports" / "cost-ledger.xml"
            with redirect_stdout(io.StringIO()):
                code = main(
                    [
                        "check",
                        "--usage",
                        str(usage),
                        "--prices",
                        str(prices),
                        "--budget",
                        str(budget),
                        "--format",
                        "junit",
                        "--output",
                        str(output),
                    ]
                )
            self.assertEqual(code, EXIT_BUDGET_EXCEEDED)
            suite = ET.fromstring(output.read_text(encoding="utf-8"))
            self.assertEqual(suite.attrib["failures"], "1")
            self.assertIsNotNone(suite.find("./testcase/failure"))

    def test_cli_error_returns_one_for_missing_usage(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["report", "--usage", "missing.jsonl", "--prices", "missing.json"])
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("usage file not found", err.getvalue())

    def test_cli_init_prices_writes_file_and_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            code = main(["init-prices", "--output", str(path), "--include-budget"])
            self.assertEqual(code, EXIT_OK)
            self.assertTrue(path.exists())
            self.assertTrue((Path(tmp) / "budget.json").exists())

    def test_cli_inspect_json_reports_missing_prices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            usage = root / "usage.jsonl"
            prices = root / "prices.json"
            usage.write_text(json.dumps({"provider": "p", "model": "unknown"}) + "\n", encoding="utf-8")
            prices.write_text(json.dumps({"prices": [{"provider": "p", "model": "m", "input_per_1m": 1, "output_per_1m": 1}]}), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["inspect", "--usage", str(usage), "--prices", str(prices), "--format", "json"])
            self.assertEqual(code, EXIT_OK)
            data = json.loads(out.getvalue())
            self.assertEqual(data["missing_prices"], [{"provider": "p", "model": "unknown"}])

    def write_files(self, root: Path, budget_amount: float = 10.0):
        usage = root / "usage.jsonl"
        prices = root / "prices.json"
        budget = root / "budget.json"
        usage.write_text(
            json.dumps(
                {
                    "provider": "p",
                    "model": "m",
                    "input_tokens": 1_000_000,
                    "output_tokens": 1_000_000,
                    "team": "platform",
                    "timestamp": "2026-01-01",
                }
            )
            + "\n",
            encoding="utf-8",
        )
        prices.write_text(json.dumps({"prices": [{"provider": "p", "model": "m", "input_per_1m": 1, "output_per_1m": 2}]}), encoding="utf-8")
        budget.write_text(json.dumps({"limits": [{"name": "cap", "scope": {"team": "platform"}, "amount": budget_amount}]}), encoding="utf-8")
        return usage, prices, budget


if __name__ == "__main__":
    unittest.main()
