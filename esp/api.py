"""ESP API — registry + audit ledger + dashboard.

Implements exactly the endpoints documented in ``api/open-influence-api.md``
that are marked *implemented* in the README's "Implemented vs Planned"
table. Nothing here advertises an endpoint that does not work.
"""

from __future__ import annotations

import csv
import io
import json
import os
import pathlib
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from esp import __version__
from esp.ledger import (
    GENESIS_PREV_HASH,
    load_private_key,
    load_public_key,
    sign_entry,
    verify_chain,
)
from esp.policy import check_political_ad
from esp.store import Store
from esp.validate import validate_audit_entry, validate_political_ad

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DASHBOARD_DIR = REPO_ROOT / "dashboard"

DEFAULT_DB = os.getenv("ESP_DB", str(REPO_ROOT / "esp.db"))
DEFAULT_KEY = os.getenv("ESP_SIGNING_KEY", str(REPO_ROOT / "data" / "demo" / "esp-dev.key"))
DEFAULT_PUB = os.getenv("ESP_PUBLIC_KEY", str(REPO_ROOT / "data" / "demo" / "esp-dev.pub"))


def create_app(
    db_path: str | None = None,
    signing_key_path: str | None = None,
    public_key_path: str | None = None,
) -> FastAPI:
    app = FastAPI(
        title="ESP — Epistemic Sovereignty Protocol",
        version=__version__,
        description="Open registry and verifiable audit ledger for political influence.",
    )

    store = Store(db_path or DEFAULT_DB)
    app.state.store = store
    app.state.signing_key_path = signing_key_path or DEFAULT_KEY
    app.state.public_key_path = public_key_path or DEFAULT_PUB

    # -- health ------------------------------------------------------------

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "healthy",
            "service": "esp",
            "version": __version__,
            "ads": store.count_ads(),
            "ledger_entries": store.ledger_count(),
        }

    # -- registry ----------------------------------------------------------

    @app.post("/api/v1/registry/ads", status_code=201)
    def create_ad(record: dict[str, Any]) -> dict[str, Any]:
        errors = validate_political_ad(record)
        if errors:
            raise HTTPException(
                status_code=422,
                detail={"error": "schema_validation_failed", "errors": errors},
            )

        policy = check_political_ad(record)
        if not policy.ok:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": "policy_violation",
                    "violations": [v.as_dict() for v in policy.violations],
                },
            )

        if store.get_ad(record["id"]) is not None:
            raise HTTPException(
                status_code=409,
                detail={"error": "already_exists", "id": record["id"]},
            )

        store.add_ad(record)
        return {"id": record["id"], "status": "created"}

    @app.get("/api/v1/registry/ads")
    def list_ads(
        payer: str | None = None,
        platform: str | None = None,
        jurisdiction: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = Query(default=100, ge=1, le=1000),
        offset: int = Query(default=0, ge=0),
    ) -> dict[str, Any]:
        records = store.list_ads(
            payer=payer,
            platform=platform,
            jurisdiction=jurisdiction,
            since=since,
            until=until,
            limit=limit,
            offset=offset,
        )
        return {"count": len(records), "total": store.count_ads(), "records": records}

    @app.get("/api/v1/registry/ads/{ad_id}")
    def get_ad(ad_id: str) -> dict[str, Any]:
        record = store.get_ad(ad_id)
        if record is None:
            raise HTTPException(status_code=404, detail={"error": "not_found", "id": ad_id})
        return record

    @app.get("/api/v1/registry/export")
    def export_ads(format: str = Query(default="jsonl", pattern="^(jsonl|csv)$")) -> Any:
        records = store.list_ads(limit=100_000)
        if format == "jsonl":
            body = "\n".join(json.dumps(r, sort_keys=True) for r in records)
            return PlainTextResponse(body + ("\n" if body else ""), media_type="application/x-ndjson")

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "jurisdiction",
                "payer_name",
                "platform",
                "spend_amount",
                "spend_currency",
                "start",
                "end",
                "cohort_size",
            ]
        )
        for r in records:
            writer.writerow(
                [
                    r["id"],
                    r["jurisdiction"],
                    r["payer"]["name"],
                    r["publisher"]["platform"],
                    r["spend"]["amount"],
                    r["spend"]["currency"],
                    r["time"]["start"],
                    r["time"]["end"],
                    r["targeting"]["cohort_size"],
                ]
            )
        return PlainTextResponse(buf.getvalue(), media_type="text/csv")

    # -- ledger ------------------------------------------------------------

    @app.post("/api/v1/ledger/append", status_code=201)
    def append_ledger(entry: dict[str, Any]) -> dict[str, Any]:
        errors = validate_audit_entry(entry)
        if errors:
            raise HTTPException(
                status_code=422,
                detail={"error": "schema_validation_failed", "errors": errors},
            )

        try:
            private = load_private_key(app.state.signing_key_path)
        except FileNotFoundError:
            raise HTTPException(
                status_code=503,
                detail={
                    "error": "signing_key_unavailable",
                    "message": "no signing key configured; set ESP_SIGNING_KEY",
                },
            )

        # The server owns prev_hash and the signature. A client cannot
        # choose its own predecessor.
        unsigned = {k: v for k, v in entry.items() if k not in ("hash", "sig", "prev_hash")}
        unsigned["prev_hash"] = store.last_ledger_hash() or GENESIS_PREV_HASH
        signed = sign_entry(unsigned, private)

        store.append_ledger_entry(signed)
        return {"id": signed["id"], "hash": signed["hash"], "prev_hash": signed["prev_hash"]}

    @app.get("/api/v1/ledger/verify")
    def verify_ledger() -> dict[str, Any]:
        try:
            public = load_public_key(app.state.public_key_path)
        except FileNotFoundError:
            raise HTTPException(
                status_code=503,
                detail={"error": "public_key_unavailable"},
            )
        report = verify_chain(store.ledger_entries(), public)
        return report.as_dict()

    @app.get("/api/v1/ledger/entries")
    def ledger_entries(limit: int = Query(default=100, ge=1, le=1000)) -> dict[str, Any]:
        entries = list(store.ledger_entries())[:limit]
        return {"count": len(entries), "entries": entries}

    # -- dashboard ---------------------------------------------------------

    if DASHBOARD_DIR.is_dir():
        app.mount("/dashboard", StaticFiles(directory=str(DASHBOARD_DIR), html=True), name="dashboard")

        @app.get("/", response_class=HTMLResponse)
        def root() -> HTMLResponse:
            index = DASHBOARD_DIR / "index.html"
            if index.exists():
                return HTMLResponse(index.read_text(encoding="utf-8"))
            return HTMLResponse("<h1>ESP</h1><p>Dashboard not built.</p>")

    return app


def __getattr__(name: str) -> Any:
    """Lazily build the default app for ``uvicorn esp.api:app``.

    Building it at import time would create ``esp.db`` as a side effect of
    merely importing this module, which breaks test isolation.
    """
    if name == "app":
        global app
        app = create_app()
        return app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
