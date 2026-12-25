"""Schema validation for ESP records.

Validates against the JSON Schemas in ``schemas/`` using JSON Schema
draft 2020-12, with format checking enabled (``date-time`` etc. are
actually checked — the v0.1 CLI never passed a FormatChecker, so every
format assertion was silently ignored).
"""

from __future__ import annotations

import json
import pathlib
from typing import Any, Iterable, Iterator

from jsonschema import Draft202012Validator, FormatChecker

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SCHEMA_DIR = REPO_ROOT / "schemas"

POLITICAL_AD_SCHEMA = SCHEMA_DIR / "political_ad.schema.json"
AUDIT_LEDGER_SCHEMA = SCHEMA_DIR / "audit_ledger.schema.json"

_VALIDATORS: dict[pathlib.Path, Draft202012Validator] = {}

#: Formats the schemas rely on. ``date-time`` is only registered when the
#: optional ``rfc3339-validator`` package is installed; without it a
#: FormatChecker silently checks nothing, which is exactly the v0.1 bug.
REQUIRED_FORMATS = ("date-time",)


def _format_checker() -> FormatChecker:
    checker = FormatChecker()
    missing = [f for f in REQUIRED_FORMATS if f not in checker.checkers]
    if missing:
        raise RuntimeError(
            "jsonschema cannot check these formats: "
            + ", ".join(missing)
            + ". Install rfc3339-validator (it is a declared dependency)."
        )
    return checker


def _validator(schema_path: pathlib.Path) -> Draft202012Validator:
    """Load (and cache) a validator for a schema file."""
    schema_path = pathlib.Path(schema_path)
    if schema_path not in _VALIDATORS:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        _VALIDATORS[schema_path] = Draft202012Validator(
            schema, format_checker=_format_checker()
        )
    return _VALIDATORS[schema_path]


def validate_record(record: Any, schema_path: pathlib.Path) -> list[str]:
    """Return a list of human-readable validation errors (empty == valid)."""
    errors = sorted(
        _validator(schema_path).iter_errors(record),
        key=lambda e: list(e.absolute_path),
    )
    out: list[str] = []
    for err in errors:
        where = "/".join(str(p) for p in err.absolute_path) or "<root>"
        out.append(f"{where}: {err.message}")
    return out


def validate_political_ad(record: Any) -> list[str]:
    return validate_record(record, POLITICAL_AD_SCHEMA)


def validate_audit_entry(record: Any) -> list[str]:
    return validate_record(record, AUDIT_LEDGER_SCHEMA)


def read_jsonl(path: str | pathlib.Path) -> Iterator[dict]:
    """Yield records from a JSONL file, skipping blank lines.

    The v0.1 CLI read a single JSON object, so the repo's own
    ``example_ads.jsonl`` could not be validated at all.
    """
    with pathlib.Path(path).open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {exc}") from exc


def validate_jsonl(path: str | pathlib.Path, schema_path: pathlib.Path) -> list[str]:
    """Validate every record in a JSONL file. Returns errors prefixed by line."""
    errors: list[str] = []
    for lineno, record in enumerate(read_jsonl(path), start=1):
        for err in validate_record(record, schema_path):
            errors.append(f"line {lineno}: {err}")
    return errors


def iter_errors(records: Iterable[Any], schema_path: pathlib.Path) -> Iterator[str]:
    for i, record in enumerate(records):
        for err in validate_record(record, schema_path):
            yield f"record {i}: {err}"
