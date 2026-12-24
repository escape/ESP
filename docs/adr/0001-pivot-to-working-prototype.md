# ADR-0001: Pivot from skeleton to working prototype

- **Status:** Accepted
- **Date:** 2026-12-24
- **Supersedes:** the v0.1.0-skeleton state (tag `v0.1.0-skeleton`, commit `87be298`)

## Context

ESP shipped in 2026 as a specification with a software costume: ~130 lines of
code across four files, all in a single commit, plus ~500 lines of prose
(manifesto, threat model, policy baseline, governance, spec).

The prose was the substance. The code was not:

- `registry_app.py` served `/health` and a static JSON blob. None of the
  endpoints in `api/open-influence-api.md` existed.
- `observatory_app.js` advertised `/api/v1/search`, `/analysis`, `/download`
  and implemented none of them; every URL returned the same JSON.
- No signing code existed anywhere. Both sample records carried
  `"SIG_PLACEHOLDER"`. The "cryptographically verifiable hash-chained ledger"
  — the core claim of the project — was 0% implemented.
- `espctl validate` could not validate the repo's own `example_ads.jsonl`
  (it read a single JSON object, not JSONL) and never passed a
  `FormatChecker`, so every `date-time` format went unchecked.
- The README documented four directories that did not exist in the remote
  (`scripts/`, `infra/terraform/`, `ingestion/scrapers/`,
  `docs/pilots/municipal/` — git does not track empty directories), claimed
  services "restart automatically on failure" with no `restart:` policy in
  `compose.yml`, and claimed AGPL-3.0 with no `LICENSE` file present.

For a project whose entire argument is *accountability*, shipping stubs that
overstate what they do is the one failure mode it cannot afford.

## Decision

Rebuild as a working prototype whose claims are executable, and delete
anything that is not.

1. **One stack.** A single Python application: FastAPI + uvicorn, SQLite via
   stdlib `sqlite3`, `jsonschema` with `FormatChecker`, `cryptography`
   (Ed25519), `rfc8785` (JCS canonicalization). The Flask registry and the
   Node observatory are **removed**, not deprecated. The dashboard becomes a
   single static `index.html` served by the same app — no Node, no npm, no
   build step, no CORS.
2. **Delete unreachable interfaces.** Endpoints that are not implemented are
   removed from the code and listed as *planned* in an
   "Implemented vs Planned" table in the README. No 501 stubs, no fake
   `/api/v1/search`.
3. **Policy as code.** `legal/policy/esp-policy.md` stops being prose and
   becomes `esp/policy.py`: cohort floor (N >= 1000), rejection of protected
   attributes in targeting parameters, required disclosure fields. Violations
   are structured and returned as 422 with reasons.
4. **Ledger crypto is real and offline-verifiable.** Entry hash is
   `sha256(JCS(entry without hash and sig))`; signature is Ed25519 over the
   canonical bytes; `prev_hash` chains entries; genesis is 32 zero bytes.
   `espctl ledger verify --key <pub>` re-walks the chain and checks every
   signature with no network access. A tamper test proves it fails on a
   one-byte mutation.
5. **A development keypair ships in `data/demo/`** so a stranger can
   `git clone && make verify-demo`. It is public, labelled as such, and must
   never sign real records.
6. **First real connector: the EU DSA Transparency Database.** Chosen because
   it is public, unauthenticated, and contains real EU-served ad records with
   targeting parameters and reach. Its limits are documented field-by-field
   in `ingestion/dsa/mapping.md` — including the fact that it covers *all*
   ads, so a documented "is this political?" filter is required, and that
   `funding_chain` is usually absent in the source.

## Consequences

**Positive**
- Every claim in the README is backed by a command that can be run.
- The ledger claim becomes independently checkable by a third party, which is
  the only form of credibility that matters for this project.
- The policy baseline becomes enforceable rather than aspirational — a
  property no comparable transparency project ships.
- One language, one process, one container: a contributor can hold the whole
  system in their head.

**Negative / accepted costs**
- The Node observatory is gone. Anyone who wanted a React/Svelte frontend
  must add it back deliberately.
- SQLite is single-writer. Fine for a municipal pilot; not a national
  registry. Documented as a known limit, not hidden.
- The DSA connector will produce records with missing `funding_chain` and
  imperfect political-ad classification. The mapping document states this
  rather than papering over it.
- The pre-rebuild state is preserved only as the `v0.1.0-skeleton` tag. The
  old stub services are not recoverable from `main`.

## Alternatives considered

- **Path A — keep it a spec repo, delete the code.** Cheaper, and defensible.
  Rejected because a working prototype is what makes the municipal-pilot
  argument land.
- **Keep both stacks and implement both.** Rejected: two runtimes for ~130
  lines of existing code is all cost and no benefit.
- **Hand-roll the hash chain without a canonicalization standard.** Rejected:
  JSON canonicalization is where naive ledger implementations break. RFC 8785
  is the detail that signals the claim was taken seriously.
