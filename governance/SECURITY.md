# Security

## Reporting a vulnerability

**Do not open a public issue for security problems.**

Use GitHub's private vulnerability reporting on this repository
(Security → Report a vulnerability). That channel is monitored by the
maintainer listed in `MAINTAINERS.md`.

We aim to acknowledge reports within 7 days. This is a best-effort,
single-maintainer project — there is no bug bounty and no formal SLA.

## Scope

In scope:
- The registry API and its validation / policy checks
- The audit ledger: hash chain, canonicalization, signature verification
- The ingestion pipeline and its data handling

Out of scope:
- Vulnerabilities in third-party dependencies (report upstream)
- Findings that require a compromised host or a leaked private key

## Cryptographic material

The repository ships a **development keypair** under `data/demo/` so that
`espctl ledger verify` can be run by anyone on a fresh clone. That key is
public, is not a secret, and **must never be used to sign real records**.
Production deployments generate their own keypair; see `docs/adr/0001-*.md`.
