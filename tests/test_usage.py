import json
import tempfile
import unittest
from pathlib import Path

from model_cost_ledger.usage import UsageError, inspect_usage, normalize_usage_row, read_usage_files


class UsageTests(unittest.TestCase):
    def test_normalize_usage_defaults(self):
        record = normalize_usage_row({"provider": "p", "model": "m"})
        self.assertEqual(record.requests, 1)
        self.assertEqual(record.input_tokens, 0)
        self.assertEqual(record.month, "unknown")

    def test_normalize_usage_rejects_missing_provider(self):
        with self.assertRaises(UsageError):
            normalize_usage_row({"model": "m"})

    def test_normalize_usage_rejects_negative_tokens(self):
        with self.assertRaises(UsageError):
            normalize_usage_row({"provider": "p", "model": "m", "input_tokens": -1})

    def test_normalize_usage_rejects_zero_requests(self):
        with self.assertRaises(UsageError):
            normalize_usage_row({"provider": "p", "model": "m", "requests": 0})

    def test_month_from_iso_timestamp(self):
        record = normalize_usage_row({"provider": "p", "model": "m", "timestamp": "2026-02-03T01:02:03Z"})
        self.assertEqual(record.month, "2026-02")

    def test_read_jsonl_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            jsonl = root / "usage.jsonl"
            csv_path = root / "usage.csv"
            jsonl.write_text(json.dumps({"provider": "p", "model": "m", "input_tokens": 1}) + "\n", encoding="utf-8")
            csv_path.write_text("provider,model,input_tokens\np,m,2\n", encoding="utf-8")
            records = read_usage_files([str(jsonl), str(csv_path)])
            self.assertEqual(len(records), 2)
            self.assertEqual(sum(item.input_tokens for item in records), 3)

    def test_read_usage_rejects_unknown_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.txt"
            path.write_text("x", encoding="utf-8")
            with self.assertRaises(UsageError):
                read_usage_files([str(path)])

    def test_inspect_usage_summarizes(self):
        records = [
            normalize_usage_row({"provider": "p", "model": "m", "requests": 2, "timestamp": "2026-01-01"}),
            normalize_usage_row({"provider": "p", "model": "n", "requests": 3, "timestamp": "2026-02-01"}),
        ]
        info = inspect_usage(records)
        self.assertEqual(info["records"], 2)
        self.assertEqual(info["requests"], 5)
        self.assertEqual(info["months"], ["2026-01", "2026-02"])


if __name__ == "__main__":
    unittest.main()
