from __future__ import annotations

import statistics
from typing import Dict, Iterable, List

from .ledger import CostedRecord


def detect_anomalies(costed: Iterable[CostedRecord], multiplier: float = 3.0) -> List[Dict[str, object]]:
    items = list(costed)
    anomalies: List[Dict[str, object]] = []
    if not items:
        return anomalies

    costs = [item.total_cost for item in items]
    mean = statistics.fmean(costs)
    stdev = statistics.pstdev(costs) if len(costs) > 1 else 0.0
    threshold = mean + multiplier * stdev

    for item in items:
        reasons = []
        if stdev > 0 and item.total_cost > threshold:
            reasons.append("cost_spike")
        token_total = item.usage.input_tokens + item.usage.output_tokens + item.usage.cached_tokens
        if token_total == 0:
            reasons.append("zero_tokens")
        if item.usage.requests > 1000 and token_total < item.usage.requests:
            reasons.append("many_requests_low_tokens")
        if reasons:
            anomalies.append(
                {
                    "provider": item.usage.provider,
                    "model": item.usage.model,
                    "team": item.usage.team or "unassigned",
                    "project": item.usage.project or "unassigned",
                    "month": item.usage.month,
                    "total_cost": item.total_cost,
                    "requests": item.usage.requests,
                    "reasons": reasons,
                    "source": item.usage.source,
                    "line": item.usage.line,
                }
            )
    return anomalies
