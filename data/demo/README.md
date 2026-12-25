# Demo ledger and dev keypair

**The private key in this directory is public. It is committed on
purpose. It must never sign real records.**

These files exist so that anyone can verify the audit ledger offline
without trusting a server, and so that `make verify` has something to
verify.

| File | What it is |
|---|---|
| `esp-dev.key` | A throwaway Ed25519 private key. Public by design. |
| `esp-dev.pub` | The matching public key. |
| `entry_0001.json` | The first audit entry, before signing. |
| `entry_0002.json` | The second audit entry, before signing. |
| `ledger.jsonl` | The signed, hash-chained result of appending both. |

## Verify it yourself

```bash
make verify
# or
espctl ledger verify data/demo/ledger.jsonl --public-key data/demo/esp-dev.pub
# OK  2 entry/entries verified against data/demo/esp-dev.pub
```

Edit a single byte of `ledger.jsonl` and the same command reports
`hash_mismatch` and `signature_invalid` and exits non-zero.

## Rebuild it from scratch

```bash
espctl keygen --private /tmp/dev.key --public /tmp/dev.pub --force
rm -f /tmp/ledger.jsonl
espctl ledger append /tmp/ledger.jsonl entry_0001.json --signing-key /tmp/dev.key
espctl ledger append /tmp/ledger.jsonl entry_0002.json --signing-key /tmp/dev.key
espctl ledger verify /tmp/ledger.jsonl --public-key /tmp/dev.pub
```

The hashes come out **identical** to the committed ledger. The entry
hashes cover the canonical JSON of the entry, not the key, so the chain
is reproducible by anyone. Only the signatures differ, because they are
made with the new keypair.

## For real deployments

Generate a fresh keypair, keep the private key out of version control
(set `ESP_SIGNING_KEY` to a path outside the repository), and publish
only the public key. See `governance/SECURITY.md`.
