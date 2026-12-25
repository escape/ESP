# ESP Open Influence API (draft)

Base URL: `/api/v1`

This document is the **target** surface. The table below says which
parts of it exist today. Anything marked *Planned* returns 404 — it is
not stubbed, not faked, and not advertised by the dashboard.

## Implementation status

| Endpoint | Status | Notes |
|---|---|---|
| `POST /registry/ads` | **Implemented** | Schema-validated, then policy-checked. 422 on either failure, 409 on duplicate id. |
| `GET  /registry/ads/{id}` | **Implemented** | 404 when absent. |
| `GET  /registry/ads` | **Implemented** | Filters: `payer`, `platform`, `jurisdiction`, `since`, `until`; `limit` (1–1000), `offset`. |
| `GET  /registry/export` | **Implemented** | `?format=jsonl` (default) or `?format=csv`. |
| `PUT  /registry/ads/{id}` | **Planned** | Records are immutable in the prototype; corrections are new records. |
| `POST /ledger/append` | **Implemented** | Server owns `prev_hash` and `sig`; client-supplied values are stripped. 503 if no signing key. |
| `GET  /ledger/verify` | **Implemented** | Verifies the whole chain against the configured public key. |
| `GET  /ledger/entries` | **Implemented** | `?limit=` (1–1000). |
| `GET  /ledger/verify/{id}` | **Planned** | Single-entry verification; today use `espctl ledger verify` offline. |
| `GET  /ledger/stream` | **Planned** | No SSE/WebSocket tail yet. |
| `POST /auth/researcher-token` | **Planned** | No auth layer in the prototype. |
| `GET  /me/quotas` | **Planned** | Depends on the token endpoint. |

Also implemented, outside the `/api/v1` prefix:

| Endpoint | Status | Notes |
|---|---|---|
| `GET /health` | **Implemented** | Service name, version, ad count, ledger entry count. |
| `GET /` | **Implemented** | The dashboard (`dashboard/index.html`). |
| `GET /dashboard` | **Implemented** | Static mount of the dashboard directory. |
| `GET /docs` | **Implemented** | FastAPI's generated OpenAPI UI. |

## Endpoints

### Registry
- `POST /registry/ads` — create a political ad record (validated against `political_ad.schema.json`)
- `GET  /registry/ads/{id}` — fetch by id
- `GET  /registry/ads` — list/filter (query by payer, publisher, date range, tags, jurisdiction)
- `PUT  /registry/ads/{id}` — update (with audit trail) — *planned*
- `GET  /registry/export` — bulk export (JSONL/CSV)

### Audit Ledger
- `POST /ledger/append` — append signed audit event (body validated against `audit_ledger.schema.json`)
- `GET  /ledger/verify` — verify hash chain + signature
- `GET  /ledger/entries` — list entries
- `GET  /ledger/verify/{id}` — verify a single entry — *planned*
- `GET  /ledger/stream` — tail events (SSE/WebSocket) — *planned*

### Researcher Access
- `POST /auth/researcher-token` — request scoped token (organization, use-case) — *planned*
- `GET  /me/quotas` — see rate limits — *planned*

## Status Codes
- 200 OK, 201 Created, 400 ValidationError, 401/403 Unauthorized, 409 Conflict, 422 SignatureInvalid

In the prototype, validation and policy failures both return **422**
with a structured `detail` object (`error`, plus `errors` or
`violations`). A missing signing or public key returns **503**.

## Notes
- Personally identifiable data is *not* stored in the registry. Targeting is represented as **declared parameters** and **cohort sizes** only.
- All write operations emit an audit trail event.
- The ledger is append-only at the storage layer: SQLite triggers
  `RAISE(ABORT, ...)` on `UPDATE` and `DELETE` of ledger rows.
