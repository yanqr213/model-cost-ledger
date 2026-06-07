import unittest

from model_cost_ledger.ledger import aggregate, calculate_cost, cost_records, parse_group_by, totals
from model_cost_ledger.prices import PriceError, parse_price_table
from model_cost_ledger.usage import normalize_usage_row


class PriceLedgerTests(unittest.TestCase):
    def make_prices(self):
        return parse_price_table(
            {
                "currency": "USD",
                "prices": [
                    {"provider": "*", "model": "*", "input_per_1m": 10, "output_per_1m": 20},
                    {"provider": "p", "model": "m", "input_per_1m": 1, "output_per_1m": 2, "cached_input_per_1m": 0.5},
                ],
            }
        )

    def test_price_specific_match_wins(self):
        prices = self.make_prices()
        price = prices.match("p", "m")
        self.assertEqual(price.input_per_1m, 1)

    def test_price_fallback_match(self):
        prices = self.make_prices()
        price = prices.match("other", "model")
        self.assertEqual(price.output_per_1m, 20)

    def test_price_missing_without_fallback(self):
        prices = parse_price_table({"prices": [{"provider": "p", "model": "m", "input_per_1m": 1, "output_per_1m": 1}]})
        with self.assertRaises(PriceError):
            prices.match("x", "y")

    def test_rejects_negative_price(self):
        with self.assertRaises(PriceError):
            parse_price_table({"prices": [{"provider": "p", "model": "m", "input_per_1m": -1, "output_per_1m": 1}]})

    def test_calculate_cost_includes_cached_tokens(self):
        record = normalize_usage_row(
            {"provider": "p", "model": "m", "input_tokens": 1_000_000, "output_tokens": 2_000_000, "cached_tokens": 1_000_000}
        )
        costed = calculate_cost(record, self.make_prices())
        self.assertAlmostEqual(costed.total_cost, 5.5)

    def test_parse_group_by_rejects_invalid_dimension(self):
        with self.assertRaises(ValueError):
            parse_group_by("team,bad")

    def test_aggregate_by_team_project_month(self):
        records = [
            normalize_usage_row({"provider": "p", "model": "m", "input_tokens": 100, "team": "a", "project": "x", "timestamp": "2026-01-01"}),
            normalize_usage_row({"provider": "p", "model": "m", "input_tokens": 200, "team": "a", "project": "x", "timestamp": "2026-01-02"}),
        ]
        rows = aggregate(cost_records(records, self.make_prices()), ["team", "project", "month"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["input_tokens"], 300)
        self.assertEqual(rows[0]["team"], "a")

    def test_totals(self):
        records = [
            normalize_usage_row({"provider": "p", "model": "m", "requests": 2, "input_tokens": 1_000_000}),
            normalize_usage_row({"provider": "p", "model": "m", "requests": 3, "output_tokens": 1_000_000}),
        ]
        summary = totals(cost_records(records, self.make_prices()))
        self.assertEqual(summary["requests"], 5)
        self.assertAlmostEqual(summary["total_cost"], 3.0)


if __name__ == "__main__":
    unittest.main()
