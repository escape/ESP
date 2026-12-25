"""Tests for the DSA Transparency Database connector.

The connector's job is to be *honest* about what the DSA database does
not contain. These tests check the mapping and, just as importantly,
that the gaps are recorded rather than papered over.
"""

from __future__ import annotations

import json
import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ingestion.dsa import connector  # noqa: E402

from esp.validate import validate_audit_entry  # noqa: E402

SAMPLES = REPO_ROOT / "data" / "samples"


def _statement(**overrides) -> dict:
    base = {
        "uuid": "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0",
        "application_date": "2025-10-01T12:00:00Z",
        "platform_name": "ExamplePlatform",
        "content_type": "POST",
        "decision_visibility": ["REMOVAL"],
        "decision_ground": "ILLEGAL_OR_HARMFUL_SPEECH",
        "territorial_scope": ["IT"],
    }
    base.update(overrides)
    return base


# --------------------------------------------------------------------------
# mapping
# --------------------------------------------------------------------------


def test_convert_statement_maps_core_fields():
    entry = connector.convert_statement(_statement())

    assert entry["id"] == "dsa_0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"
    assert entry["event_time"] == "2025-10-01T12:00:00Z"
    assert entry["system"] == "ExamplePlatform"
    assert entry["rule"] == "REMOVAL"
    assert entry["content_ref"].startswith("dsa:POST:")
    assert entry["cohort"]["descriptor"] == "IT"


def test_converted_entry_validates_against_audit_schema():
    entry = connector.convert_statement(_statement())
    assert validate_audit_entry(entry) == []


def test_gaps_are_zero_and_flagged():
    """cohort.size and score do not exist in the DSA database."""
    entry = connector.convert_statement(_statement())

    assert entry["cohort"]["size"] == 0
    assert entry["score"] == 0.0
    assert "not present in the DSA" in entry["notes"]
    assert "Do not read them as measurements" in entry["notes"]


def test_chain_fields_are_empty_placeholders():
    """prev_hash and sig are the chain's to fill, not the connector's."""
    entry = connector.convert_statement(_statement())
    assert entry["prev_hash"] == ""
    assert entry["sig"] == ""



def test_territorial_scope_is_not_treated_as_cohort_size():
    """A scope list is a descriptor, never a count."""
    entry = connector.convert_statement(_statement(territorial_scope=["IT", "FR", "DE"]))
    assert entry["cohort"]["size"] == 0
    assert entry["cohort"]["descriptor"] == "IT,FR,DE"


def test_naive_timestamp_gets_utc_suffix():
    entry = connector.convert_statement(_statement(application_date="2025-10-02T08:30:00"))
    assert entry["event_time"] == "2025-10-02T08:30:00Z"


def test_offset_timestamp_is_preserved():
    entry = connector.convert_statement(_statement(application_date="2025-10-03T19:45:00+02:00"))
    assert entry["event_time"] == "2025-10-03T19:45:00+02:00"


def test_decision_ground_used_when_visibility_absent():
    statement = _statement()
    del statement["decision_visibility"]
    entry = connector.convert_statement(statement)
    assert entry["rule"] == "ILLEGAL_OR_HARMFUL_SPEECH"


def test_missing_decision_is_unspecified():
    statement = _statement()
    del statement["decision_visibility"]
    del statement["decision_ground"]
    entry = connector.convert_statement(statement)
    assert entry["rule"] == "unspecified"


def test_missing_uuid_raises():
    statement = _statement()
    del statement["uuid"]
    with pytest.raises(ValueError, match="no uuid"):
        connector.convert_statement(statement)


def test_missing_timestamp_raises():
    statement = _statement()
    del statement["application_date"]
    with pytest.raises(ValueError, match="application_date"):
        connector.convert_statement(statement)


# --------------------------------------------------------------------------
# convert() over many statements
# --------------------------------------------------------------------------


def test_convert_skips_unmappable_statements():
    statements = [
        _statement(uuid="a"),
        {"application_date": "2025-10-01T00:00:00Z"},  # no uuid
        _statement(uuid="b"),
    ]
    entries = list(connector.convert(statements))
    assert [e["id"] for e in entries] == ["dsa_a", "dsa_b"]


def test_convert_of_sample_file():
    statements = list(connector.read_statements(SAMPLES / "dsa_statements.jsonl"))
    entries = list(connector.convert(statements))

    # The sample has four statements, one of which has no uuid.
    assert len(statements) == 4
    assert len(entries) == 3
    for entry in entries:
        assert validate_audit_entry(entry) == []


def test_write_entries_roundtrip(tmp_path):
    entries = list(connector.convert([_statement()]))
    out = tmp_path / "entries.jsonl"
    written = connector.write_entries(out, entries)

    assert written == 1
    lines = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert lines == entries


# --------------------------------------------------------------------------
# fetch() — the network boundary
# --------------------------------------------------------------------------


def test_fetch_accepts_a_bare_list(monkeypatch):
    payload = json.dumps([_statement()]).encode("utf-8")

    class FakeResponse:
        def read(self):
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(connector.urllib.request, "urlopen", lambda *a, **k: FakeResponse())
    statements = connector.fetch(limit=1)
    assert len(statements) == 1
    assert statements[0]["uuid"] == "0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0"


def test_fetch_accepts_a_content_wrapper(monkeypatch):
    payload = json.dumps({"content": [_statement()]}).encode("utf-8")

    class FakeResponse:
        def read(self):
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(connector.urllib.request, "urlopen", lambda *a, **k: FakeResponse())
    assert len(connector.fetch(limit=1)) == 1


def test_fetch_rejects_an_unexpected_shape(monkeypatch):
    payload = json.dumps({"unexpected": True}).encode("utf-8")

    class FakeResponse:
        def read(self):
            return payload

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(connector.urllib.request, "urlopen", lambda *a, **k: FakeResponse())
    with pytest.raises(RuntimeError, match="unexpected response shape"):
        connector.fetch(limit=1)


def test_fetch_wraps_network_errors(monkeypatch):
    def boom(*args, **kwargs):
        raise connector.urllib.error.URLError("no route to host")

    monkeypatch.setattr(connector.urllib.request, "urlopen", boom)
    with pytest.raises(RuntimeError, match="could not reach the DSA Transparency Database"):
        connector.fetch(limit=1)


# --------------------------------------------------------------------------
# CLI wiring
# --------------------------------------------------------------------------


def test_cli_dsa_convert(tmp_path, capsys):
    from esp.cli import main

    out = tmp_path / "entries.jsonl"
    code = main(["dsa", "convert", str(SAMPLES / "dsa_statements.jsonl"), "--out", str(out)])

    assert code == 0
    assert out.exists()
    lines = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 3
    assert "skipped 1 statement" in capsys.readouterr().err


def test_cli_dsa_convert_output_can_be_appended_to_a_ledger(tmp_path, keypair):
    """The whole point: DSA statements become a verifiable ledger."""
    from esp.cli import main
    from esp.ledger import load_public_key, read_chain, verify_chain

    private, public = keypair
    entries = tmp_path / "entries.jsonl"
    ledger = tmp_path / "ledger.jsonl"

    assert main(["dsa", "convert", str(SAMPLES / "dsa_statements.jsonl"), "--out", str(entries)]) == 0

    for i, line in enumerate(entries.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        one = tmp_path / f"entry_{i}.json"
        one.write_text(line, encoding="utf-8")
        assert main(["ledger", "append", str(ledger), str(one), "--signing-key", str(private)]) == 0

    chain = list(read_chain(ledger))
    assert len(chain) == 3
    assert verify_chain(chain, load_public_key(public)).ok
