"""Validation tests — JSON Schema 2020-12 with format checking."""

from __future__ import annotations

import copy
import json

from esp.validate import (
    AUDIT_LEDGER_SCHEMA,
    POLITICAL_AD_SCHEMA,
    read_jsonl,
    validate_audit_entry,
    validate_jsonl,
    validate_political_ad,
)


def test_sample_ad_is_valid(example_ad):
    assert validate_political_ad(example_ad) == []


def test_sample_audit_entry_is_valid(example_audit):
    assert validate_audit_entry(example_audit) == []


def test_missing_required_field_is_reported(example_ad):
    bad = copy.deepcopy(example_ad)
    del bad["spend"]
    errors = validate_political_ad(bad)
    assert errors
    assert any("spend" in e for e in errors)


def test_wrong_type_is_reported(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["spend"]["amount"] = "ten thousand"
    errors = validate_political_ad(bad)
    assert any("amount" in e for e in errors)


def test_bad_datetime_format_is_reported(example_ad):
    """v0.1 never passed a FormatChecker, so this was silently accepted."""
    bad = copy.deepcopy(example_ad)
    bad["time"]["start"] = "not-a-timestamp"
    errors = validate_political_ad(bad)
    assert any("start" in e for e in errors)


def test_bad_audit_datetime_format_is_reported(example_audit):
    bad = copy.deepcopy(example_audit)
    bad["event_time"] = "yesterday"
    errors = validate_audit_entry(bad)
    assert any("event_time" in e for e in errors)


def test_unknown_field_is_reported(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["totally_made_up"] = 1
    errors = validate_political_ad(bad)
    assert errors


def test_read_jsonl_skips_blank_lines(tmp_path):
    path = tmp_path / "records.jsonl"
    path.write_text('{"a": 1}\n\n{"a": 2}\n', encoding="utf-8")
    assert list(read_jsonl(path)) == [{"a": 1}, {"a": 2}]


def test_read_jsonl_rejects_invalid_json(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text("{oops}\n", encoding="utf-8")
    try:
        list(read_jsonl(path))
    except ValueError as exc:
        assert "invalid JSON" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_validate_jsonl_prefixes_errors_with_line_number(tmp_path, example_ad):
    bad = copy.deepcopy(example_ad)
    del bad["payer"]

    path = tmp_path / "records.jsonl"
    path.write_text(
        json.dumps(example_ad) + "\n" + json.dumps(bad) + "\n", encoding="utf-8"
    )

    errors = validate_jsonl(path, POLITICAL_AD_SCHEMA)
    assert errors
    assert all(e.startswith("line 2:") for e in errors)


def test_validate_jsonl_accepts_the_repo_sample():
    from esp.validate import REPO_ROOT

    path = REPO_ROOT / "data" / "samples" / "example_ads.jsonl"
    assert validate_jsonl(path, POLITICAL_AD_SCHEMA) == []


def test_audit_schema_path_exists():
    assert AUDIT_LEDGER_SCHEMA.exists()
    assert POLITICAL_AD_SCHEMA.exists()
