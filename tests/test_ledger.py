"""Ledger tests — canonical hashing, signatures, chain verification."""

from __future__ import annotations

import copy
import json

import pytest

from esp.ledger import (
    GENESIS_PREV_HASH,
    canonical_bytes,
    entry_hash,
    generate_keypair,
    load_private_key,
    load_public_key,
    read_chain,
    sign_entry,
    verify_chain,
    verify_entry_signature,
    write_chain,
    write_keypair,
)


def _signed(entry: dict, private) -> dict:
    unsigned = {k: v for k, v in entry.items() if k not in ("hash", "sig", "prev_hash")}
    unsigned["prev_hash"] = GENESIS_PREV_HASH
    return sign_entry(unsigned, private)


def test_canonical_bytes_is_key_order_independent():
    a = {"b": 1, "a": 2}
    b = {"a": 2, "b": 1}
    assert canonical_bytes(a) == canonical_bytes(b)


def test_canonical_bytes_excludes_hash_and_sig():
    entry = {"id": "x", "hash": "deadbeef", "sig": "c2ln"}
    assert b"hash" not in canonical_bytes(entry)
    assert b"sig" not in canonical_bytes(entry)


def test_hash_is_stable_across_key_order():
    a = {"id": "x", "n": 1}
    b = {"n": 1, "id": "x"}
    assert entry_hash(a) == entry_hash(b)


def test_hash_changes_when_content_changes():
    a = {"id": "x", "n": 1}
    b = {"id": "x", "n": 2}
    assert entry_hash(a) != entry_hash(b)


def test_sign_and_verify_roundtrip(example_audit):
    private, public = generate_keypair()
    signed = _signed(example_audit, private)

    assert signed["hash"] == entry_hash(signed)
    assert verify_entry_signature(signed, public) is True


def test_signature_fails_under_a_different_key(example_audit):
    private, _ = generate_keypair()
    _, other_public = generate_keypair()
    signed = _signed(example_audit, private)

    assert verify_entry_signature(signed, other_public) is False


def test_tampering_breaks_the_hash(example_audit):
    private, public = generate_keypair()
    signed = _signed(example_audit, private)

    tampered = copy.deepcopy(signed)
    tampered["rule"] = "boost_low_engagement"

    assert entry_hash(tampered) != tampered["hash"]
    assert verify_entry_signature(tampered, public) is False


def test_verify_chain_accepts_an_intact_chain(example_audit):
    private, public = generate_keypair()

    first = _signed(example_audit, private)
    second = sign_entry(
        {
            **{k: v for k, v in example_audit.items() if k not in ("hash", "sig", "prev_hash")},
            "id": "audit_0002",
            "prev_hash": first["hash"],
        },
        private,
    )

    report = verify_chain([first, second], public)
    assert report.ok is True
    assert report.entries == 2
    assert report.problems == []


def test_verify_chain_detects_a_broken_link(example_audit):
    private, public = generate_keypair()

    first = _signed(example_audit, private)
    second = sign_entry(
        {
            **{k: v for k, v in example_audit.items() if k not in ("hash", "sig", "prev_hash")},
            "id": "audit_0002",
            "prev_hash": "f" * 64,  # wrong predecessor
        },
        private,
    )

    report = verify_chain([first, second], public)
    assert report.ok is False
    codes = {p.code for p in report.problems}
    assert "prev_hash_mismatch" in codes


def test_verify_chain_detects_a_modified_entry(example_audit):
    private, public = generate_keypair()
    signed = _signed(example_audit, private)

    tampered = copy.deepcopy(signed)
    tampered["score"] = 0.01

    report = verify_chain([tampered], public)
    assert report.ok is False
    codes = {p.code for p in report.problems}
    assert "hash_mismatch" in codes
    assert "signature_invalid" in codes


def test_verify_chain_detects_a_removed_entry(example_audit):
    """Dropping the first entry leaves a chain that does not start at genesis."""
    private, public = generate_keypair()

    first = _signed(example_audit, private)
    second = sign_entry(
        {
            **{k: v for k, v in example_audit.items() if k not in ("hash", "sig", "prev_hash")},
            "id": "audit_0002",
            "prev_hash": first["hash"],
        },
        private,
    )

    report = verify_chain([second], public)
    assert report.ok is False
    assert any(p.code == "prev_hash_mismatch" for p in report.problems)


def test_empty_chain_is_ok():
    _, public = generate_keypair()
    report = verify_chain([], public)
    assert report.ok is True
    assert report.entries == 0


def test_keypair_roundtrip_through_disk(tmp_path):
    private_path = tmp_path / "k.key"
    public_path = tmp_path / "k.pub"
    write_keypair(private_path, public_path)

    private = load_private_key(private_path)
    public = load_public_key(public_path)

    signed = _signed({"id": "x"}, private)
    assert verify_entry_signature(signed, public) is True


def test_chain_file_roundtrip(tmp_path, example_audit):
    private, public = generate_keypair()
    signed = _signed(example_audit, private)

    path = tmp_path / "ledger.jsonl"
    write_chain(path, [signed])

    entries = list(read_chain(path))
    assert len(entries) == 1
    assert verify_chain(entries, public).ok is True


def test_read_chain_rejects_invalid_json(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError):
        list(read_chain(path))


def test_report_serialises_to_json(example_audit):
    private, public = generate_keypair()
    signed = _signed(example_audit, private)
    report = verify_chain([signed], public)

    payload = json.loads(json.dumps(report.as_dict()))
    assert payload["ok"] is True
    assert payload["entries"] == 1
