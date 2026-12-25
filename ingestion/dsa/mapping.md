# DSA Transparency Database → ESP record mapping

The EU Digital Services Act Transparency Database is the first real
data source for ESP. Platforms publish statements of reasons for
content they restrict, and the Commission publishes them as a public
dataset. It is the closest thing to a legally mandated, machine-readable
record of platform moderation decisions that exists today.

This document records **exactly** what the database gives us, what it
does not, and how each field maps onto an ESP political ad record. The
gaps are the point: a mapping that pretends the DSA database is a
political advertising registry would be dishonest.

## What the DSA Transparency Database is

- **Source**: <https://transparency.dsa.ec.europa.eu/>
- **Access**: public web UI, plus a bulk download and a REST API
  (`/api/v1/statements-of-reasons`).
- **Unit of record**: a *statement of reason* — one platform's
  justification for one moderation decision (removal, demotion,
  suspension, age restriction, …).
- **Legal basis**: DSA Art. 24(5) and Art. 17. Platforms must publish
  statements of reasons for restrictions imposed on users.
- **Licence**: Commission reuse policy; attribution required.

## What it is not

This is the critical section. The DSA database is **not** a political
advertising registry.

| ESP needs | DSA database has it? |
|---|---|
| Who paid for the content | **No.** Statements of reason do not identify a payer. |
| How much was spent | **No.** There is no spend field. |
| Targeting parameters | **No.** The database records the *decision*, not the targeting. |
| Cohort size | **No.** |
| Funding chain | **No.** |
| Creative hash | **No.** There is a content identifier, not a hash of the creative. |
| Jurisdiction | **Partially.** The platform's operating country, not the ad's target jurisdiction. |
| Time window | **Partially.** The decision time, not the ad's run window. |

So the DSA database cannot populate a political ad record on its own.
What it *can* do is populate the **audit ledger**: it is a real,
legally mandated, machine-readable stream of platform decisions that
ESP can ingest, hash-chain and make independently verifiable.

That is the honest use of this source, and it is the one implemented
in `ingestion/dsa/connector.py`.

## Field mapping — statement of reason → audit ledger entry

| DSA field | ESP audit entry field | Notes |
|---|---|---|
| `uuid` | `id` | Prefixed `dsa_` to avoid collisions with other sources. |
| `decision_visibility` / `decision_ground` | `rule` | The decision type, e.g. `REMOVAL`, `DEMOTION`. |
| `content_type` | `content_ref` | Not a hash. Recorded as `dsa:<content_type>:<uuid>` so it is traceable but not mistaken for a creative hash. |
| `application_date` | `event_time` | ISO 8601; normalised to UTC with a `Z` suffix. |
| `platform_name` | `system` | The emitting platform. |
| `territorial_scope` | `cohort.descriptor` | A scope string, not a cohort. See the gap note below. |
| — | `cohort.size` | **Not available.** Set to `0` and flagged. |
| — | `score` | **Not available.** Set to `0.0` and flagged. |

### The two fields we cannot fill honestly

`cohort.size` and `score` are required by the audit ledger schema, and
the DSA database has no equivalent. The connector sets them to `0` and
`0.0` and records the fact in the entry's `notes` field:

```
notes: "dsa-import: cohort.size and score are not present in the DSA
        Transparency Database; set to 0. Do not read them as measurements."
```

This is deliberate. A verifier reading the ledger can see that the
value is a placeholder rather than a measurement, because the entry
says so. Silently inventing a plausible number would be worse than
leaving a zero that is documented.

## What the connector does not do

- It does not claim a statement of reason is a political ad.
- It does not infer a payer, a spend, or a targeting profile.
- It does not treat `territorial_scope` as a cohort size.
- It does not write to the registry (`/api/v1/registry/ads`). Only the
  ledger.

## Running it

```sh
# Fetch a page of statements of reason and write them as audit entries
espctl dsa fetch --limit 100 --out data/dsa/entries.jsonl

# Or convert a bulk download you already have
espctl dsa convert data/dsa/statements.jsonl --out data/dsa/entries.jsonl

# Then append them to a ledger and verify offline
espctl ledger append data/dsa/ledger.jsonl data/dsa/entries.jsonl \
    --signing-key data/demo/esp-dev.key
espctl ledger verify data/dsa/ledger.jsonl --public-key data/demo/esp-dev.pub
```

The connector is offline-testable: `convert` takes a local JSONL file
and needs no network. `fetch` is the only part that touches the
network, and it is a thin wrapper over the public REST API.

## References

- DSA Transparency Database: <https://transparency.dsa.ec.europa.eu/>
- DSA Art. 24(5) — transparency reporting obligations
- DSA Art. 17 — statement of reasons
- ESP audit ledger schema: `schemas/audit_ledger.schema.json`
