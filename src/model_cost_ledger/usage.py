from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional


TOKEN_FIELDS = ("input_tokens", "output_tokens", "cached_tokens")
DIMENSION_FIELDS = ("provider", "model", "user", "team", "project")


class UsageError(ValueError):
    """Raised when a usage file or row is invalid."""


@dataclass(frozen=True)
class UsageRecord:
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    requests: int = 1
    user: str = ""
    team: str = ""
    project: str = ""
    timestamp: str = ""
    source: str = ""
    line: int = 0

    @property
    def month(self) -> str:
        if not self.timestamp:
            return "unknown"
        value = self.timestamp.strip()
        if len(value) >= 7 and value[4] == "-" and value[:4].isdigit():
            return value[:7]
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m")
        except ValueError:
            return "unknown"


def read_usage_files(paths: Iterable[str]) -> List[UsageRecord]:
    records: List[UsageRecord] = []
    for path_text in paths:
        path = Path(path_text)
        if not path.exists():
            raise UsageError(f"usage file not found: {path}")
        suffix = path.suffix.lower()
        if suffix == ".jsonl":
            records.extend(read_jsonl_usage(path))
        elif suffix == ".csv":
            records.extend(read_csv_usage(path))
        else:
            raise UsageError(f"unsupported usage file type: {path.suffix or '(none)'}")
    if not records:
        raise UsageError("no usage records found")
    return records


def read_jsonl_usage(path: Path) -> List[UsageRecord]:
    records: List[UsageRecord] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise UsageError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(row, dict):
                raise UsageError(f"{path}:{line_number}: usage row must be an object")
            records.append(normalize_usage_row(row, str(path), line_number))
    return records


def read_csv_usage(path: Path) -> List[UsageRecord]:
    records: List[UsageRecord] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise UsageError(f"{path}: CSV header is required")
        for line_number, row in enumerate(reader, start=2):
            records.append(normalize_usage_row(row, str(path), line_number))
    return records


def normalize_usage_row(row: Mapping[str, object], source: str = "", line: int = 0) -> UsageRecord:
    provider = _required_text(row, "provider", source, line)
    model = _required_text(row, "model", source, line)
    return UsageRecord(
        provider=provider,
        model=model,
        input_tokens=_nonnegative_int(row.get("input_tokens", 0), "input_tokens", source, line),
        output_tokens=_nonnegative_int(row.get("output_tokens", 0), "output_tokens", source, line),
        cached_tokens=_nonnegative_int(row.get("cached_tokens", 0), "cached_tokens", source, line),
        requests=_positive_int(row.get("requests", 1), "requests", source, line),
        user=_optional_text(row.get("user", "")),
        team=_optional_text(row.get("team", "")),
        project=_optional_text(row.get("project", "")),
        timestamp=_optional_text(row.get("timestamp", "")),
        source=source,
        line=line,
    )


def inspect_usage(records: Iterable[UsageRecord]) -> Dict[str, object]:
    items = list(records)
    providers = sorted({record.provider for record in items})
    models = sorted({f"{record.provider}/{record.model}" for record in items})
    months = sorted({record.month for record in items})
    return {
        "records": len(items),
        "providers": providers,
        "models": models,
        "months": months,
        "input_tokens": sum(record.input_tokens for record in items),
        "output_tokens": sum(record.output_tokens for record in items),
        "cached_tokens": sum(record.cached_tokens for record in items),
        "requests": sum(record.requests for record in items),
    }


def _location(source: str, line: int) -> str:
    if source and line:
        return f"{source}:{line}: "
    if source:
        return f"{source}: "
    return ""


def _required_text(row: Mapping[str, object], field: str, source: str, line: int) -> str:
    value = _optional_text(row.get(field, ""))
    if not value:
        raise UsageError(f"{_location(source, line)}missing required field: {field}")
    return value


def _optional_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _nonnegative_int(value: object, field: str, source: str, line: int) -> int:
    parsed = _parse_int(value, field, source, line)
    if parsed < 0:
        raise UsageError(f"{_location(source, line)}{field} must be >= 0")
    return parsed


def _positive_int(value: object, field: str, source: str, line: int) -> int:
    parsed = _parse_int(value, field, source, line)
    if parsed <= 0:
        raise UsageError(f"{_location(source, line)}{field} must be > 0")
    return parsed


def _parse_int(value: object, field: str, source: str, line: int) -> int:
    if value is None or value == "":
        return 0
    try:
        if isinstance(value, float) and not value.is_integer():
            raise ValueError
        text = str(value).strip()
        if "." in text:
            number = float(text)
            if not number.is_integer():
                raise ValueError
            return int(number)
        return int(text)
    except (TypeError, ValueError):
        raise UsageError(f"{_location(source, line)}{field} must be an integer")
