from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, List, Mapping

from .ledger import CostedRecord


class BudgetError(ValueError):
    """Raised when a budget file is invalid."""


SAMPLE_BUDGET = {
    "version": 1,
    "currency": "USD",
    "limits": [
        {"name": "platform monthly", "scope": {"team": "platform", "month": "2026-01"}, "amount": 10.00},
        {"name": "demo project", "scope": {"project": "demo"}, "amount": 5.00}
    ]
}


def load_budget(path_text: str) -> Dict[str, object]:
    path = Path(path_text)
    if not path.exists():
        raise BudgetError(f"budget file not found: {path}")
    if path.suffix.lower() != ".json":
        raise BudgetError("only JSON budget files are supported")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BudgetError(f"{path}: invalid JSON: {exc.msg}") from exc
    validate_budget(data)
    return data


def validate_budget(data: object) -> None:
    if not isinstance(data, Mapping):
        raise BudgetError("budget must be a JSON object")
    limits = data.get("limits")
    if not isinstance(limits, list):
        raise BudgetError("budget must contain a limits list")
    for index, limit in enumerate(limits):
        if not isinstance(limit, Mapping):
            raise BudgetError(f"limits[{index}] must be an object")
        scope = limit.get("scope")
        if not isinstance(scope, Mapping) or not scope:
            raise BudgetError(f"limits[{index}].scope must be a non-empty object")
        amount = limit.get("amount")
        try:
            amount_number = float(amount)
        except (TypeError, ValueError):
            raise BudgetError(f"limits[{index}].amount must be a number")
        if amount_number < 0:
            raise BudgetError(f"limits[{index}].amount must be >= 0")


def evaluate_budgets(costed: Iterable[CostedRecord], budget: Mapping[str, object]) -> List[Dict[str, object]]:
    items = list(costed)
    breaches: List[Dict[str, object]] = []
    limits = budget.get("limits", [])
    for index, limit in enumerate(limits):
        assert isinstance(limit, Mapping)
        scope = limit["scope"]
        assert isinstance(scope, Mapping)
        amount = float(limit["amount"])
        matching = [item for item in items if _matches_scope(item, scope)]
        actual = sum(item.total_cost for item in matching)
        if actual > amount:
            breaches.append(
                {
                    "name": str(limit.get("name", f"limit-{index + 1}")),
                    "scope": dict(scope),
                    "amount": amount,
                    "actual": actual,
                    "over_by": actual - amount,
                    "currency": str(budget.get("currency", matching[0].currency if matching else "USD")),
                    "records": len(matching),
                }
            )
    return breaches


def dump_sample_budget() -> str:
    return json.dumps(SAMPLE_BUDGET, indent=2, sort_keys=False) + "\n"


def _matches_scope(item: CostedRecord, scope: Mapping[str, object]) -> bool:
    for field, expected in scope.items():
        actual = item.usage.month if field == "month" else getattr(item.usage, field, "")
        if str(actual or "unassigned").lower() != str(expected).lower():
            return False
    return True
