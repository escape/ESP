# ESP — Epistemic Sovereignty Protocol

---

![ESP banner](esp-banner.png "ESP banner")

## Why ESP

Without transparency, democracy devolves into a managed attention market. ESP provides the **minimum viable infrastructure** for citizens to see **who paid**, **who was targeted**, **what was shown**, and **how it was amplified**.

---

## Status: v0.2.0-alpha — a working prototype

This repository is a **vertical slice that runs**, not a specification.
The 2026 skeleton is preserved as the `v0.1.0-skeleton` tag; the
rationale for the rebuild is in
[`docs/adr/0001-pivot-to-working-prototype.md`](docs/adr/0001-pivot-to-working-prototype.md).

The one claim that matters: **the audit ledger verifies offline.** It is
Ed25519-signed and hash-chained over RFC 8785 canonical JSON, and a
third party can check it with nothing but the entries and a public key.
A verifier that trusts the server is not a verifier.

### Implemented vs Planned

| Capability | Status | Where |
|---|---|---|
| Political ad JSON Schema (draft 2020-12, format-checked) | **Implemented** | `schemas/political_ad.schema.json`, `esp/validate.py` |
| Audit ledger JSON Schema | **Implemented** | `schemas/audit_ledger.schema.json` |
| Policy baseline as executable checks (cohort floor N≥1000, protected attributes, required disclosures) | **Implemented** | `esp/policy.py` |
| Ed25519 hash-chained ledger, RFC 8785 canonical hashing | **Implemented** | `esp/ledger.py` |
| Offline chain verification | **Implemented** | `espctl ledger verify` |
| SQLite registry + append-only ledger (enforced by trigger) | **Implemented** | `esp/store.py` |
| REST API: registry CRUD, export, ledger append/verify | **Implemented** | `esp/api.py` |
| Dashboard (single static `index.html`, no build step) | **Implemented** | `dashboard/index.html` |
| CLI (`espctl`) | **Implemented** | `esp/cli.py` |
| DSA Transparency Database connector | **Implemented** | `ingestion/dsa/` |
| Single-container Docker deployment | **Implemented** | `infra/docker/` |
| CI (tests on every push) | **Implemented** | `.github/workflows/ci.yml` |
| Researcher API tokens / access gates | **Planned** | — |
| Quarterly algorithmic transparency reports | **Planned** | — |
| Municipal pilot pack | **Planned** | — |
| Platform ad-library scrapers | **Planned** | — |
| Reciprocity (citizen profile inspection) | **Planned** | — |

Nothing in this repository advertises an endpoint that does not work.

---

## Quick Start

```bash
git clone <your-repo-url> esp
cd esp

make install     # create .venv and install esp + dev deps
make test        # 103 tests
make demo        # validate, policy-check and hash the sample records
make verify      # verify the committed demo ledger offline
make serve       # API + dashboard on http://127.0.0.1:8000
```

Or with Docker — one container, one port:

```bash
docker compose -f infra/docker/compose.yml up --build
# http://localhost:8000          dashboard
# http://localhost:8000/docs     OpenAPI
# http://localhost:8000/health   health
```

### The CLI

```bash
espctl validate data/samples/example_ad.json
espctl validate data/samples/example_audit.json --schema audit
espctl policy   data/samples/example_ad.json
espctl hash     data/samples/example_ad.json
espctl keygen   --private my.key --public my.pub
espctl ledger append ledger.jsonl entry.json --signing-key my.key
espctl ledger verify ledger.jsonl --public-key my.pub
espctl dsa convert statements.jsonl --out entries.jsonl
espctl serve
```

Everything except `serve` and `dsa fetch` works offline and needs no
server.

### Verifying a ledger yourself

```bash
espctl ledger verify data/demo/ledger.jsonl --public-key data/demo/esp-dev.pub
# OK  2 entry/entries verified against data/demo/esp-dev.pub
```

Edit any byte of the ledger and the same command reports
`hash_mismatch` and `signature_invalid` and exits non-zero.

> **The demo keypair in `data/demo/` is public.** It exists so the demo
> ledger can be verified by anyone. It must never sign real records.

---

## Core Principles

1. **Transparency of influence** (funding, creative, distribution)
2. **Algorithmic auditability** (amplification rationale + logs)
3. **Data minimization in politics** (no exploitative microtargeting)
4. **Reciprocity** (citizens can inspect profiles/inferences used to target them)
5. **Accountability of automation** (a human entity is responsible)

---

## Architecture

One stack: Python. FastAPI + SQLite + a static HTML dashboard. No Node,
no npm, no build step, no CORS.

```
esp/                 the package
  validate.py        JSON Schema validation (format checking enabled)
  policy.py          the policy baseline as executable checks
  ledger.py          Ed25519 hash-chained ledger, RFC 8785 canonical JSON
  store.py           SQLite persistence, append-only ledger by trigger
  api.py             FastAPI app: registry, export, ledger, dashboard
  cli.py             espctl
dashboard/
  index.html         single-file dashboard, no dependencies
ingestion/
  dsa/               DSA Transparency Database connector + mapping.md
schemas/             JSON Schemas (draft 2020-12)
data/
  samples/           example records
  demo/              a signed two-entry ledger + the public dev keypair
tests/               103 tests
```

### Components

- **Open Influence Registry**: JSON/CSV datasets of political spend and
  targeting (`schemas/political_ad.schema.json`).
- **Audit Ledger**: hash-chained, signed log of amplification and
  targeting decisions (`schemas/audit_ledger.schema.json`).
- **ESP API**: REST surface for the registry and the ledger
  (`api/open-influence-api.md`).
- **Dashboard**: search, filter and export, served from the same origin
  as the API.

---

## Repository Layout

```
esp/
├─ .github/workflows/ci.yml          # tests on every push
├─ api/
│  ├─ open-influence-api.md          # ESP API surface
│  └─ examples/examples.http         # HTTP samples
├─ audit-ledger/README.md
├─ dashboard/
│  ├─ index.html                     # the dashboard (no build step)
│  └─ README.md
├─ data/
│  ├─ samples/                       # example records
│  └─ demo/                          # signed demo ledger + public dev key
├─ docs/
│  ├─ adr/0001-pivot-to-working-prototype.md
│  ├─ manifesto.md
│  ├─ governance.md
│  └─ roadmap.md
├─ esp/                              # the Python package
├─ governance/
│  ├─ CODE_OF_CONDUCT.md
│  ├─ CONTRIBUTING.md
│  ├─ SECURITY.md
│  └─ MAINTAINERS.md
├─ infra/docker/
│  ├─ Dockerfile                     # one container, non-root
│  └─ compose.yml
├─ ingestion/
│  ├─ dsa/                           # DSA Transparency Database connector
│  └─ pipelines/load_samples.py
├─ legal/policy/esp-policy.md
├─ registries/README.md
├─ schemas/
│  ├─ political_ad.schema.json
│  └─ audit_ledger.schema.json
├─ specs/esp-spec.md
├─ tests/
├─ threat-model/threat-model.md
├─ Makefile
└─ pyproject.toml
```

---

## Minimal Specs (fast read)

- **Political Ad Record**: who paid, who published, what creative,
  when/where, targeting, spend, provenance hashes.
- **Audit Entry**: which system amplified what content for which cohort,
  with what rule and score, at what time.
- **Open Influence API**: registry CRUD, signed ledger append, bulk
  export. See `api/open-influence-api.md` for which endpoints are
  implemented.

---

## The DSA Transparency Database

The EU DSA Transparency Database is the first real data source. It
publishes *statements of reason* — one platform's justification for one
moderation decision.

It is **not** a political advertising registry: it has no payer, no
spend, no targeting and no cohort size. So the connector maps statements
of reason onto **audit ledger entries**, and
[`ingestion/dsa/mapping.md`](ingestion/dsa/mapping.md) records every gap
explicitly. The two required fields the database does not contain are
set to zero and flagged in the entry's `notes`.

---

## Pilot: Municipal Playbook (TL;DR)

1. Pass a city ordinance requiring any paid political content **shown to city residents** to be logged in an **ESP-compliant registry**.
2. Tie city communications procurement to ESP compliance.
3. Launch an **observatory microsite** showing money flows and targeting patterns.
4. Publish quarterly **transparency reports** + referrals to national authorities.

The municipal pilot pack is a **planned deliverable** — it does not exist
in the repository yet. See the roadmap.

---

## Roadmap (first year)

- Q1: schema v1, sample ingestors, dashboard MVP, municipal pilot
- Q2: audit ledger v1, signing + proofs, first public report
- Q3: researcher API gates, red-team drills, two more pilots
- Q4: standards alignment w/ NGOs + regulators, v1.0 release

---

## Governance & License

- **License (code):** AGPL‑3.0 — full text in [`LICENSE`](LICENSE)
- **Docs / datasets:** CC BY 4.0
- See `governance/*` for maintainers, contributing, security, and CoC.

---

## Credits

(...)
