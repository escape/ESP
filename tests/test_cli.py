"""Tests for the ``espctl`` command line.

The append path is the one that matters most: it is the only way a
ledger file gets written, and it used to validate the entry *before*
filling in ``prev_hash`` and ``sig``, so it could never succeed.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from esp.cli import main
from esp.ledger import GENESIS_PREV_HASH, load_public_key, read_chain, verify_chain

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SAMPLES = REPO_ROOT / "data" / "samples"


def _entry(entry_id: str = "audit_test_0001") -> dict:
    """A minimal valid audit entry, without prev_hash or sig."""
    return {
        "id": entry_id,
        "event_time": "2025-10-10T09:40:37.048221Z",
        "system": "test-system",
        "content_ref": "a" * 64,
        "cohort": {"size": 5000, "descriptor": "geo:IT-VE"},
        "rule": "boost_high_engagement",
        "score": 0.5,
    }


def _write_entry(tmp_path: pathlib.Path, entry: dict, name: str = "entry.json") -> pathlib.Path:
    path = tmp_path / name
    path.write_text(json.dumps(entry), encoding="utf-8")
    return path


# --------------------------------------------------------------------------
# validate
# --------------------------------------------------------------------------


def test_validate_accepts_sample_ad(capsys):
    code = main(["validate", str(SAMPLES / "example_ad.json")])
    assert code == 0
    assert "OK" in capsys.readouterr().out


def test_validate_accepts_sample_audit(capsys):
    code = main(["validate", str(SAMPLES / "example_audit.json"), "--schema", "audit"])
    assert code == 0


def test_validate_rejects_bad_record(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"id": "x"}), encoding="utf-8")
    code = main(["validate", str(bad)])
    assert code == 1
    assert "INVALID" in capsys.readouterr().err


def test_validate_reads_jsonl(tmp_path, capsys):
    ad = json.loads((SAMPLES / "example_ad.json").read_text(encoding="utf-8"))
    jsonl = tmp_path / "ads.jsonl"
    jsonl.write_text(json.dumps(ad) + "\n" + json.dumps(ad) + "\n", encoding="utf-8")
    code = main(["validate", str(jsonl)])
    assert code == 0
    assert "2 record(s)" in capsys.readouterr().out


# --------------------------------------------------------------------------
# policy
# --------------------------------------------------------------------------


def test_policy_accepts_sample(capsys):
    code = main(["policy", str(SAMPLES / "example_ad.json")])
    assert code == 0
    assert "OK" in capsys.readouterr().out


def test_policy_rejects_small_cohort(tmp_path, capsys):
    ad = json.loads((SAMPLES / "example_ad.json").read_text(encoding="utf-8"))
    ad["targeting"]["cohort_size"] = 10
    path = tmp_path / "ad.json"
    path.write_text(json.dumps(ad), encoding="utf-8")
    code = main(["policy", str(path)])
    assert code == 1
    assert "cohort_below_floor" in capsys.readouterr().err


# --------------------------------------------------------------------------
# hash
# --------------------------------------------------------------------------


def test_hash_is_stable_and_64_hex(capsys):
    main(["hash", str(SAMPLES / "example_ad.json")])
    first = capsys.readouterr().out.strip()
    main(["hash", str(SAMPLES / "example_ad.json")])
    second = capsys.readouterr().out.strip()
    assert first == second
    assert len(first) == 64
    assert all(c in "0123456789abcdef" for c in first)


# --------------------------------------------------------------------------
# keygen
# --------------------------------------------------------------------------


def test_keygen_writes_both_keys(tmp_path, capsys):
    private = tmp_path / "k.key"
    public = tmp_path / "k.pub"
    code = main(["keygen", "--private", str(private), "--public", str(public)])
    assert code == 0
    assert private.exists() and public.exists()
    assert "BEGIN PRIVATE KEY" in private.read_text(encoding="utf-8")
    assert "BEGIN PUBLIC KEY" in public.read_text(encoding="utf-8")


def test_keygen_refuses_to_overwrite_without_force(tmp_path, capsys):
    private = tmp_path / "k.key"
    public = tmp_path / "k.pub"
    main(["keygen", "--private", str(private), "--public", str(public)])
    original = private.read_text(encoding="utf-8")

    code = main(["keygen", "--private", str(private), "--public", str(public)])
    assert code == 1
    assert private.read_text(encoding="utf-8") == original

    code = main(["keygen", "--private", str(private), "--public", str(public), "--force"])
    assert code == 0
    assert private.read_text(encoding="utf-8") != original


# --------------------------------------------------------------------------
# ledger append — the path that used to be impossible
# --------------------------------------------------------------------------


def test_ledger_append_creates_chain_from_genesis(tmp_path, keypair, capsys):
    private, public = keypair
    ledger = tmp_path / "ledger.jsonl"
    entry = _write_entry(tmp_path, _entry())

    code = main(
        ["ledger", "append", str(ledger), str(entry), "--signing-key", str(private)]
    )
    assert code == 0

    entries = list(read_chain(ledger))
    assert len(entries) == 1
    assert entries[0]["prev_hash"] == GENESIS_PREV_HASH
    assert entries[0]["sig"]
    assert entries[0]["hash"]

    report = verify_chain(entries, load_public_key(public))
    assert report.ok, report.as_dict()


def test_ledger_append_links_second_entry(tmp_path, keypair):
    private, public = keypair
    ledger = tmp_path / "ledger.jsonl"
    first = _write_entry(tmp_path, _entry("audit_0001"), "e1.json")
    second = _write_entry(tmp_path, _entry("audit_0002"), "e2.json")

    assert main(["ledger", "append", str(ledger), str(first), "--signing-key", str(private)]) == 0
    assert main(["ledger", "append", str(ledger), str(second), "--signing-key", str(private)]) == 0

    entries = list(read_chain(ledger))
    assert len(entries) == 2
    assert entries[1]["prev_hash"] == entries[0]["hash"]
    assert verify_chain(entries, load_public_key(public)).ok


def test_ledger_append_ignores_client_supplied_prev_hash(tmp_path, keypair):
    """A client cannot choose its own predecessor."""
    private, public = keypair
    ledger = tmp_path / "ledger.jsonl"
    entry = _entry()
    entry["prev_hash"] = "f" * 64
    entry["sig"] = "not-a-real-signature"
    path = _write_entry(tmp_path, entry)

    assert main(["ledger", "append", str(ledger), str(path), "--signing-key", str(private)]) == 0

    entries = list(read_chain(ledger))
    assert entries[0]["prev_hash"] == GENESIS_PREV_HASH
    assert verify_chain(entries, load_public_key(public)).ok


def test_ledger_append_rejects_invalid_entry(tmp_path, keypair, capsys):
    private, _ = keypair
    ledger = tmp_path / "ledger.jsonl"
    path = _write_entry(tmp_path, {"id": "only-an-id"})

    code = main(["ledger", "append", str(ledger), str(path), "--signing-key", str(private)])
    assert code == 1
    assert "INVALID" in capsys.readouterr().err
    assert not ledger.exists()


def test_ledger_append_missing_signing_key(tmp_path, capsys):
    ledger = tmp_path / "ledger.jsonl"
    path = _write_entry(tmp_path, _entry())
    code = main(
        ["ledger", "append", str(ledger), str(path), "--signing-key", str(tmp_path / "nope.key")]
    )
    assert code == 1
    assert "signing key not found" in capsys.readouterr().err


# --------------------------------------------------------------------------
# ledger verify
# --------------------------------------------------------------------------


def test_ledger_verify_ok(tmp_path, keypair, capsys):
    private, public = keypair
    ledger = tmp_path / "ledger.jsonl"
    path = _write_entry(tmp_path, _entry())
    main(["ledger", "append", str(ledger), str(path), "--signing-key", str(private)])
    capsys.readouterr()

    code = main(["ledger", "verify", str(ledger), "--public-key", str(public)])
    assert code == 0
    assert "OK" in capsys.readouterr().out


def test_ledger_verify_detects_tampering(tmp_path, keypair, capsys):
    private, public = keypair
    ledger = tmp_path / "ledger.jsonl"
    path = _write_entry(tmp_path, _entry())
    main(["ledger", "append", str(ledger), str(path), "--signing-key", str(private)])

    # Rewrite the score in place — the hash and signature no longer match.
    entries = list(read_chain(ledger))
    entries[0]["score"] = 0.99
    ledger.write_text(json.dumps(entries[0]) + "\n", encoding="utf-8")
    capsys.readouterr()

    code = main(["ledger", "verify", str(ledger), "--public-key", str(public)])
    assert code == 1
    err = capsys.readouterr().err
    assert "hash_mismatch" in err
    assert "signature_invalid" in err


def test_ledger_verify_json_output(tmp_path, keypair, capsys):
    private, public = keypair
    ledger = tmp_path / "ledger.jsonl"
    path = _write_entry(tmp_path, _entry())
    main(["ledger", "append", str(ledger), str(path), "--signing-key", str(private)])
    capsys.readouterr()

    code = main(["ledger", "verify", str(ledger), "--public-key", str(public), "--json"])
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["entries"] == 1
    assert report["problems"] == []


def test_ledger_verify_missing_public_key(tmp_path, capsys):
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    code = main(["ledger", "verify", str(ledger), "--public-key", str(tmp_path / "nope.pub")])
    assert code == 1
    assert "public key not found" in capsys.readouterr().err


# --------------------------------------------------------------------------
# the committed demo ledger
# --------------------------------------------------------------------------


def test_demo_ledger_verifies_offline(capsys):
    """``make verify`` must pass on the committed demo ledger."""
    demo = REPO_ROOT / "data" / "demo"
    code = main(
        [
            "ledger",
            "verify",
            str(demo / "ledger.jsonl"),
            "--public-key",
            str(demo / "esp-dev.pub"),
        ]
    )
    assert code == 0, capsys.readouterr().err
