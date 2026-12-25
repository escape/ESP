"""ESP — Epistemic Sovereignty Protocol.

A minimal, verifiable registry for political influence data:

- ``esp.validate``  schema validation (JSON Schema 2020-12 + format checks)
- ``esp.policy``    the ESP policy baseline, as executable checks
- ``esp.ledger``    Ed25519 hash-chained audit ledger, verifiable offline
- ``esp.store``     SQLite persistence
- ``esp.api``       FastAPI application (registry + ledger + dashboard)
"""

__version__ = "0.2.0"
