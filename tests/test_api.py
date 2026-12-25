"""API tests — the endpoints documented in api/open-influence-api.md."""

from __future__ import annotations

import copy


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "healthy"
    assert body["service"] == "esp"
    assert body["ads"] == 0
    assert body["ledger_entries"] == 0


def test_create_and_fetch_ad(client, example_ad):
    r = client.post("/api/v1/registry/ads", json=example_ad)
    assert r.status_code == 201
    assert r.json() == {"id": "ad_001", "status": "created"}

    r = client.get("/api/v1/registry/ads/ad_001")
    assert r.status_code == 200
    assert r.json()["id"] == "ad_001"
    assert r.json()["payer"]["name"] == "Citizens for Clarity"


def test_duplicate_ad_is_rejected(client, example_ad):
    assert client.post("/api/v1/registry/ads", json=example_ad).status_code == 201
    r = client.post("/api/v1/registry/ads", json=example_ad)
    assert r.status_code == 409
    assert r.json()["detail"]["error"] == "already_exists"


def test_missing_ad_is_404(client):
    r = client.get("/api/v1/registry/ads/does_not_exist")
    assert r.status_code == 404
    assert r.json()["detail"]["error"] == "not_found"


def test_schema_invalid_ad_is_422(client, example_ad):
    bad = copy.deepcopy(example_ad)
    del bad["payer"]
    r = client.post("/api/v1/registry/ads", json=bad)
    assert r.status_code == 422
    assert r.json()["detail"]["error"] == "schema_validation_failed"


def test_policy_violation_is_422(client, example_ad):
    bad = copy.deepcopy(example_ad)
    bad["targeting"]["cohort_size"] = 50
    r = client.post("/api/v1/registry/ads", json=bad)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail["error"] == "policy_violation"
    codes = {v["code"] for v in detail["violations"]}
    assert "cohort_below_floor" in codes


def test_protected_attribute_targeting_is_422(client, example_ad):
    bad = copy.deepcopy(example_ad)
    bad["targeting"]["parameters"]["religion"] = "catholic"
    r = client.post("/api/v1/registry/ads", json=bad)
    assert r.status_code == 422
    codes = {v["code"] for v in r.json()["detail"]["violations"]}
    assert "protected_attribute_targeting" in codes


def test_list_ads_filters(client, example_ad):
    client.post("/api/v1/registry/ads", json=example_ad)

    assert client.get("/api/v1/registry/ads").json()["count"] == 1
    assert client.get("/api/v1/registry/ads?jurisdiction=EU/IT").json()["count"] == 1
    assert client.get("/api/v1/registry/ads?jurisdiction=US").json()["count"] == 0
    assert client.get("/api/v1/registry/ads?payer=Clarity").json()["count"] == 1
    assert client.get("/api/v1/registry/ads?platform=Instagram").json()["count"] == 1


def test_export_jsonl_and_csv(client, example_ad):
    client.post("/api/v1/registry/ads", json=example_ad)

    r = client.get("/api/v1/registry/export?format=jsonl")
    assert r.status_code == 200
    assert "ad_001" in r.text

    r = client.get("/api/v1/registry/export?format=csv")
    assert r.status_code == 200
    assert r.text.splitlines()[0].startswith("id,jurisdiction,payer_name")


def test_ledger_append_and_verify(client, example_audit):
    r = client.post("/api/v1/ledger/append", json=example_audit)
    assert r.status_code == 201
    body = r.json()
    assert body["prev_hash"] == "0" * 64
    assert len(body["hash"]) == 64

    report = client.get("/api/v1/ledger/verify").json()
    assert report["ok"] is True
    assert report["entries"] == 1
    assert report["problems"] == []


def test_ledger_chains_prev_hash(client, example_audit):
    first = client.post("/api/v1/ledger/append", json=example_audit).json()

    second_entry = dict(example_audit, id="audit_0002")
    second = client.post("/api/v1/ledger/append", json=second_entry).json()

    assert second["prev_hash"] == first["hash"]
    assert client.get("/api/v1/ledger/verify").json()["ok"] is True


def test_ledger_ignores_client_supplied_prev_hash(client, example_audit):
    """A client cannot choose its own predecessor."""
    forged = dict(example_audit, prev_hash="f" * 64)
    body = client.post("/api/v1/ledger/append", json=forged).json()
    assert body["prev_hash"] == "0" * 64


def test_ledger_entries_endpoint(client, example_audit):
    client.post("/api/v1/ledger/append", json=example_audit)
    body = client.get("/api/v1/ledger/entries").json()
    assert body["count"] == 1
    assert body["entries"][0]["id"] == "audit_0001"


def test_ledger_append_without_signing_key_is_503(tmp_path, example_audit):
    from fastapi.testclient import TestClient

    from esp.api import create_app

    app = create_app(
        db_path=str(tmp_path / "nokey.db"),
        signing_key_path=str(tmp_path / "missing.key"),
        public_key_path=str(tmp_path / "missing.pub"),
    )
    with TestClient(app) as c:
        r = c.post("/api/v1/ledger/append", json=example_audit)
        assert r.status_code == 503
        assert r.json()["detail"]["error"] == "signing_key_unavailable"


def test_dashboard_is_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Epistemic Sovereignty Protocol" in r.text
