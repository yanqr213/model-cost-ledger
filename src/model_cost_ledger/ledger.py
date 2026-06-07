from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Sequence, Tuple

from .prices import PriceTable
from .usage import UsageRecord


SUPPORTED_GROUPS = ("provider", "model", "user", "team", "project", "month")


@dataclass(frozen=True)
class CostedRecord:
    usage: UsageRecord
    input_cost: float
    output_cost: float
    cached_cost: float
    total_cost: float
    currency: str


def calculate_cost(record: UsageRecord, prices: PriceTable) -> CostedRecord:
    price = prices.match(record.provider, record.model)
    input_cost = record.input_tokens * price.input_per_1m / 1_000_000
    output_cost = record.output_tokens * price.output_per_1m / 1_000_000
    cached_cost = record.cached_tokens * price.cached_input_per_1m / 1_000_000
    total_cost = input_cost + output_cost + cached_cost
    return CostedRecord(
        usage=record,
        input_cost=input_cost,
        output_cost=output_cost,
        cached_cost=cached_cost,
        total_cost=total_cost,
        currency=prices.currency,
    )


def cost_records(records: Iterable[UsageRecord], prices: PriceTable) -> List[CostedRecord]:
    return [calculate_cost(record, prices) for record in records]


def parse_group_by(group_by: str) -> List[str]:
    groups = [item.strip() for item in group_by.split(",") if item.strip()]
    if not groups:
        raise ValueError("group-by must contain at least one dimension")
    invalid = [item for item in groups if item not in SUPPORTED_GROUPS]
    if invalid:
        raise ValueError(f"unsupported group-by dimension(s): {', '.join(invalid)}")
    return groups


def aggregate(costed: Iterable[CostedRecord], group_fields: Sequence[str]) -> List[Dict[str, object]]:
    groups: Dict[Tuple[str, ...], Dict[str, object]] = {}
    for item in costed:
        key = tuple(_dimension_value(item.usage, field) for field in group_fields)
        row = groups.setdefault(
            key,
            {
                **{field: value for field, value in zip(group_fields, key)},
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cached_tokens": 0,
                "input_cost": 0.0,
                "output_cost": 0.0,
                "cached_cost": 0.0,
                "total_cost": 0.0,
                "currency": item.currency,
            },
        )
        row["requests"] = int(row["requests"]) + item.usage.requests
        row["input_tokens"] = int(row["input_tokens"]) + item.usage.input_tokens
        row["output_tokens"] = int(row["output_tokens"]) + item.usage.output_tokens
        row["cached_tokens"] = int(row["cached_tokens"]) + item.usage.cached_tokens
        row["input_cost"] = float(row["input_cost"]) + item.input_cost
        row["output_cost"] = float(row["output_cost"]) + item.output_cost
        row["cached_cost"] = float(row["cached_cost"]) + item.cached_cost
        row["total_cost"] = float(row["total_cost"]) + item.total_cost
    return sorted(groups.values(), key=lambda row: (-float(row["total_cost"]), tuple(str(row.get(field, "")) for field in group_fields)))


def totals(costed: Iterable[CostedRecord]) -> Dict[str, object]:
    items = list(costed)
    currency = items[0].currency if items else "USD"
    return {
        "groups": 1 if items else 0,
        "requests": sum(item.usage.requests for item in items),
        "input_tokens": sum(item.usage.input_tokens for item in items),
        "output_tokens": sum(item.usage.output_tokens for item in items),
        "cached_tokens": sum(item.usage.cached_tokens for item in items),
        "input_cost": sum(item.input_cost for item in items),
        "output_cost": sum(item.output_cost for item in items),
        "cached_cost": sum(item.cached_cost for item in items),
        "total_cost": sum(item.total_cost for item in items),
        "currency": currency,
    }


def _dimension_value(record: UsageRecord, field: str) -> str:
    if field == "month":
        return record.month
    value = getattr(record, field)
    return value if value else "unassigned"
