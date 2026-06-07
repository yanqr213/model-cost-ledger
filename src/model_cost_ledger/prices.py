from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Mapping, Optional


class PriceError(ValueError):
    """Raised when a price table is invalid or cannot match a usage row."""


@dataclass(frozen=True)
class PriceEntry:
    provider: str
    model: str
    input_per_1m: float
    output_per_1m: float
    cached_input_per_1m: float = 0.0
    currency: str = "USD"

    def specificity(self) -> int:
        return int(self.provider != "*") + int(self.model != "*")


@dataclass(frozen=True)
class PriceTable:
    currency: str
    entries: List[PriceEntry]

    def match(self, provider: str, model: str) -> PriceEntry:
        candidates = [
            entry
            for entry in self.entries
            if _matches(entry.provider, provider) and _matches(entry.model, model)
        ]
        if not candidates:
            raise PriceError(f"no price found for provider={provider!r}, model={model!r}")
        return sorted(candidates, key=lambda item: item.specificity(), reverse=True)[0]


SAMPLE_PRICES = {
    "version": 1,
    "currency": "USD",
    "note": "Example placeholder prices only. Replace with your own approved price table.",
    "prices": [
        {
            "provider": "example-ai",
            "model": "example-small",
            "input_per_1m": 0.20,
            "output_per_1m": 0.60,
            "cached_input_per_1m": 0.05
        },
        {
            "provider": "example-ai",
            "model": "example-large",
            "input_per_1m": 1.00,
            "output_per_1m": 3.00,
            "cached_input_per_1m": 0.25
        },
        {
            "provider": "*",
            "model": "*",
            "input_per_1m": 0.00,
            "output_per_1m": 0.00,
            "cached_input_per_1m": 0.00
        }
    ]
}


def load_price_table(path_text: str) -> PriceTable:
    path = Path(path_text)
    if not path.exists():
        raise PriceError(f"price file not found: {path}")
    if path.suffix.lower() != ".json":
        raise PriceError("only JSON price tables are supported without third-party dependencies")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PriceError(f"{path}: invalid JSON: {exc.msg}") from exc
    return parse_price_table(data)


def parse_price_table(data: object) -> PriceTable:
    if not isinstance(data, Mapping):
        raise PriceError("price table must be a JSON object")
    currency = str(data.get("currency", "USD")).strip() or "USD"
    raw_entries = data.get("prices")
    if not isinstance(raw_entries, list) or not raw_entries:
        raise PriceError("price table must contain a non-empty prices list")
    entries: List[PriceEntry] = []
    for index, raw_entry in enumerate(raw_entries):
        if not isinstance(raw_entry, Mapping):
            raise PriceError(f"prices[{index}] must be an object")
        provider = _required_text(raw_entry, "provider", index)
        model = _required_text(raw_entry, "model", index)
        entries.append(
            PriceEntry(
                provider=provider,
                model=model,
                input_per_1m=_nonnegative_float(raw_entry.get("input_per_1m", 0), "input_per_1m", index),
                output_per_1m=_nonnegative_float(raw_entry.get("output_per_1m", 0), "output_per_1m", index),
                cached_input_per_1m=_nonnegative_float(raw_entry.get("cached_input_per_1m", 0), "cached_input_per_1m", index),
                currency=currency,
            )
        )
    return PriceTable(currency=currency, entries=entries)


def dump_sample_prices() -> str:
    return json.dumps(SAMPLE_PRICES, indent=2, sort_keys=False) + "\n"


def _matches(pattern: str, value: str) -> bool:
    return pattern == "*" or pattern.lower() == value.lower()


def _required_text(row: Mapping[str, object], field: str, index: int) -> str:
    value = str(row.get(field, "")).strip()
    if not value:
        raise PriceError(f"prices[{index}].{field} is required")
    return value


def _nonnegative_float(value: object, field: str, index: int) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        raise PriceError(f"prices[{index}].{field} must be a number")
    if parsed < 0:
        raise PriceError(f"prices[{index}].{field} must be >= 0")
    return parsed
