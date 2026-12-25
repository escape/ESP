# Changelog

All notable changes to ESP are recorded here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- CI workflow (`.github/workflows/ci.yml`): runs the test suite on Python
  3.11 and 3.12, verifies the demo ledger offline, and validates the
  sample records on every push and pull request.
- `CHANGELOG.md` (this file).
- Implementation-status tables in `api/open-influence-api.md`, so the
  documented API surface and the running API cannot drift apart silently.

### Changed

- `README.md` rewritten for v0.2.0-alpha: an "Implemented vs Planned"
  table, a `make`-based Quick Start, CLI examples, an offline
  verification section, and the single-stack architecture.
- `dashboard/README.md` rewritten. It described the deleted Node
  observatory; it now describes the single static `index.html`.

## [0.2.0-alpha] — 2026-12-24

The pivot from specification to working prototype. The 2026 skeleton is
preserved as the `v0.1.0-skeleton` tag; the rationale is in
[`docs/adr/0001-pivot-to-working-prototype.md`](docs/adr/0001-pivot-to-working-prototype.md).

### Added

- `esp/validate.py` — JSON Schema validation (draft 2020-12) with
  format checking **enabled and required**. Raises `RuntimeError` if a
  required format checker is unavailable, rather than silently checking
  nothing.
- `esp/policy.py` — the policy baseline as executable checks: cohort
  floor N ≥ 1000, rejection of protected attributes, required
  disclosure fields.
- `esp/ledger.py` — Ed25519 hash-chained ledger over RFC 8785
  canonical JSON, with offline chain verification.
- `esp/store.py` — SQLite persistence. The ledger is append-only at the
  storage layer via `BEFORE UPDATE` / `BEFORE DELETE` triggers that
  `RAISE(ABORT, ...)`.
- `esp/api.py` — FastAPI app: registry CRUD, export (JSONL/CSV), ledger
  append and verify, health, dashboard.
- `esp/cli.py` — `espctl`: `validate`, `policy`, `hash`, `keygen`,
  `ledger append`, `ledger verify`, `dsa convert`, `dsa fetch`, `serve`.
- `dashboard/index.html` — single-file dashboard, no build step.
- `ingestion/dsa/` — EU DSA Transparency Database connector and
  `mapping.md`, which records every field the database cannot supply.
- `data/demo/` — a signed two-entry ledger and the public dev keypair
  that verifies it.
- `Makefile` — one obvious entry point: `install`, `test`, `serve`,
  `verify`, `demo`, `docker-build`, `docker-up`, `clean`.
- `infra/docker/` — single container, non-root, one port.
- `tests/` — 103 tests covering validation, policy, ledger, store, API,
  CLI and the DSA connector.
- `LICENSE` (AGPL-3.0), `pyproject.toml`, `governance/MAINTAINERS.md`,
  `governance/SECURITY.md`.

### Changed

- **Breaking:** the Node observatory service is removed. ESP is one
  stack: Python. FastAPI + SQLite + static HTML. No Node, no npm, no
  build step, no CORS.
- **Breaking:** `schemas/political_ad.schema.json` now sets
  `additionalProperties: false`. Undeclared fields are rejected instead
  of silently ignored.
- The Docker deployment is one container on one port, replacing the
  two-service compose file.

### Fixed

- `espctl ledger append` validated the entry *before* filling
  `prev_hash` and `sig`, so it could never succeed. Validation now runs
  on the completed, signed entry.
- `make verify` referenced a `data/demo/ledger.jsonl` that did not
  exist. The demo ledger is now committed and verifies offline.
- The DSA connector produced schema-invalid output (missing `prev_hash`
  and `sig`) and stringified list-valued fields as `"['IT', 'FR']"`.
  Both fixed, with tests.

## [0.1.0-skeleton] — 2026

The original specification-only skeleton: manifesto, spec, threat model,
policy, JSON Schemas, and a two-service Docker skeleton (registry +
observatory). No code that ran. Preserved as the `v0.1.0-skeleton` tag.

[Unreleased]: https://github.com/escape/esp/compare/v0.2.0-alpha...HEAD
[0.2.0-alpha]: https://github.com/escape/esp/compare/v0.1.0-skeleton...v0.2.0-alpha
[0.1.0-skeleton]: https://github.com/escape/esp/releases/tag/v0.1.0-skeleton
