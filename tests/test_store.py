"""Store tests — SQLite persistence and the append-only ledger guarantee."""

from __future__ import annotations

import sqlite3

import pytest

from esp.ledger import GENESIS_PREV_HASH, generate_keypair, sign_entry
from esp.store import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "test.db")
    yield s
    s.close()


def _signed_entry(entry: dict, private, prev_hash: str = GENESIS_PREV_HASH) -> dict:
    unsigned = {k: v for k, v in entry.items() if k not in ("hash", "sig", "prev_hash")}
    unsigned["prev_hash"] = prev_hash
    return sign_entry(unsigned, private)


def test_add_and_get_ad(store, example_ad):
    store.add_ad(example_ad)
    assert store.get_ad("ad_001") == example_ad
    assert store.count_ads() == 1


def test_get_missing_ad_returns_none(store):
    assert store.get_ad("nope") is None


def test_list_ads_filters(store, example_ad):
    store.add_ad(example_ad)

    assert len(store.list_ads()) == 1
    assert len(store.list_ads(jurisdiction="EU/IT")) == 1
    assert len(store.list_ads(jurisdiction="US")) == 0
    assert len(store.list_ads(payer="Clarity")) == 1
    assert len(store.list_ads(platform="Instagram")) == 1


def test_list_ads_pagination(store, example_ad):
    for i in range(5):
        record = dict(example_ad, id=f"ad_{i:03d}")
        store.add_ad(record)

    assert len(store.list_ads(limit=2)) == 2
    assert len(store.list_ads(limit=2, offset=4)) == 1


def test_ledger_append_and_read(store, example_audit):
    private, _ = generate_keypair()
    signed = _signed_entry(example_audit, private)

    store.append_ledger_entry(signed)

    entries = list(store.ledger_entries())
    assert len(entries) == 1
    assert entries[0]["id"] == "audit_0001"
    assert store.ledger_count() == 1


def test_last_ledger_hash_is_genesis_when_empty(store):
    assert store.last_ledger_hash() == GENESIS_PREV_HASH


def test_last_ledger_hash_tracks_the_tail(store, example_audit):
    private, _ = generate_keypair()
    first = _signed_entry(example_audit, private)
    store.append_ledger_entry(first)

    assert store.last_ledger_hash() == first["hash"]


def test_ledger_is_append_only_against_update(store, example_audit):
    """The database refuses UPDATE on the ledger table."""
    private, _ = generate_keypair()
    store.append_ledger_entry(_signed_entry(example_audit, private))

    with pytest.raises(sqlite3.IntegrityError) as exc:
        store.conn.execute("UPDATE ledger SET hash = 'x' WHERE id = 'audit_0001'")
    assert "append-only" in str(exc.value)


def test_ledger_is_append_only_against_delete(store, example_audit):
    """The database refuses DELETE on the ledger table."""
    private, _ = generate_keypair()
    store.append_ledger_entry(_signed_entry(example_audit, private))

    with pytest.raises(sqlite3.IntegrityError) as exc:
        store.conn.execute("DELETE FROM ledger WHERE id = 'audit_0001'")
    assert "append-only" in str(exc.value)


def test_ledger_rejects_duplicate_id(store, example_audit):
    private, _ = generate_keypair()
    signed = _signed_entry(example_audit, private)
    store.append_ledger_entry(signed)

    with pytest.raises(sqlite3.IntegrityError):
        store.append_ledger_entry(signed)


def test_store_persists_across_reopen(tmp_path, example_ad):
    path = tmp_path / "persist.db"

    first = Store(path)
    first.add_ad(example_ad)
    first.close()

    second = Store(path)
    assert second.count_ads() == 1
    assert second.get_ad("ad_001") == example_ad
    second.close()
