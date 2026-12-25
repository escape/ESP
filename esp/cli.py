"""``espctl`` — the ESP command line.

Subcommands
-----------
``validate``      schema-validate a political ad record or a JSONL file
``policy``        check a record against the ESP policy baseline
``hash``          print the RFC 8785 canonical hash of a record
``ledger verify`` verify a ledger JSONL file offline against a public key
``ledger append`` append a signed entry to a ledger JSONL file
``keygen``        generate an Ed25519 keypair
``dsa convert``   map DSA statements of reason to audit ledger entries
``dsa fetch``     fetch DSA statements of reason from the public API
``serve``         run the API + dashboard

Everything except ``serve`` and ``dsa fetch`` works offline and needs
no server.

"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any, Sequence

from esp import __version__
from esp.ledger import (
    GENESIS_PREV_HASH,
    entry_hash,
    load_private_key,
    load_public_key,
    read_chain,
    sign_entry,
    verify_chain,
    write_keypair,
)
from esp.policy import check_political_ad
from esp.validate import (
    AUDIT_LEDGER_SCHEMA,
    POLITICAL_AD_SCHEMA,
    read_jsonl,
    validate_audit_entry,
    validate_political_ad,
)

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def _load_records(path: str) -> list[dict[str, Any]]:
    """Load one JSON object or a JSONL file, depending on the extension."""
    p = pathlib.Path(path)
    if p.suffix == ".jsonl":
        return list(read_jsonl(p))
    return [json.loads(p.read_text(encoding="utf-8"))]


def _print_json(obj: Any) -> None:
    print(json.dumps(obj, indent=2, sort_keys=True))


# --------------------------------------------------------------------------
# validate
# --------------------------------------------------------------------------


def cmd_validate(args: argparse.Namespace) -> int:
    records = _load_records(args.path)
    if args.schema == "audit":
        errors = [e for r in records for e in validate_audit_entry(r)]
    else:
        errors = [e for r in records for e in validate_political_ad(r)]

    if errors:
        for err in errors:
            print(f"INVALID  {err}", file=sys.stderr)
        print(f"\n{len(errors)} error(s) in {len(records)} record(s)", file=sys.stderr)
        return EXIT_FAIL

    print(f"OK  {len(records)} record(s) valid against {args.schema} schema")
    return EXIT_OK


# --------------------------------------------------------------------------
# policy
# --------------------------------------------------------------------------


def cmd_policy(args: argparse.Namespace) -> int:
    records = _load_records(args.path)
    failed = 0
    for i, record in enumerate(records):
        result = check_political_ad(record)
        if result.ok:
            continue
        failed += 1
        label = record.get("id", f"record {i}")
        for violation in result.violations:
            print(
                f"VIOLATION  {label}  {violation.code}  {violation.field}: "
                f"{violation.message}",
                file=sys.stderr,
            )

    if failed:
        print(f"\n{failed} of {len(records)} record(s) violate the policy baseline", file=sys.stderr)
        return EXIT_FAIL

    print(f"OK  {len(records)} record(s) satisfy the policy baseline")
    return EXIT_OK


# --------------------------------------------------------------------------
# hash
# --------------------------------------------------------------------------


def cmd_hash(args: argparse.Namespace) -> int:
    records = _load_records(args.path)
    for record in records:
        print(entry_hash(record))
    return EXIT_OK


# --------------------------------------------------------------------------
# keygen
# --------------------------------------------------------------------------


def cmd_keygen(args: argparse.Namespace) -> int:
    private_path = pathlib.Path(args.private)
    public_path = pathlib.Path(args.public)
    if private_path.exists() and not args.force:
        print(
            f"refusing to overwrite {private_path} (use --force)",
            file=sys.stderr,
        )
        return EXIT_FAIL
    private_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    write_keypair(private_path, public_path)
    print(f"wrote {private_path}")
    print(f"wrote {public_path}")
    return EXIT_OK


# --------------------------------------------------------------------------
# ledger
# --------------------------------------------------------------------------


def cmd_ledger_verify(args: argparse.Namespace) -> int:
    try:
        public = load_public_key(args.public_key)
    except FileNotFoundError:
        print(f"public key not found: {args.public_key}", file=sys.stderr)
        return EXIT_FAIL

    entries = list(read_chain(args.ledger))
    report = verify_chain(entries, public)

    if args.json:
        _print_json(report.as_dict())
    elif report.ok:
        print(f"OK  {report.entries} entry/entries verified against {args.public_key}")
    else:
        for problem in report.problems:
            print(
                f"BROKEN  index {problem.index}  {problem.entry_id}  "
                f"{problem.code}: {problem.message}",
                file=sys.stderr,
            )
        print(
            f"\n{len(report.problems)} problem(s) in {report.entries} entry/entries",
            file=sys.stderr,
        )

    return EXIT_OK if report.ok else EXIT_FAIL


def cmd_ledger_append(args: argparse.Namespace) -> int:
    ledger_path = pathlib.Path(args.ledger)
    try:
        private = load_private_key(args.signing_key)
    except FileNotFoundError:
        print(f"signing key not found: {args.signing_key}", file=sys.stderr)
        return EXIT_FAIL

    entry = json.loads(pathlib.Path(args.entry).read_text(encoding="utf-8"))

    # The chain owns prev_hash and sig: prev_hash is the hash of the last
    # entry on disk (or the genesis value for an empty ledger), and sig is
    # produced by signing. Both are stripped from the input and filled in
    # here, so the schema check has to run on the *completed* entry rather
    # than on the raw file.
    existing = list(read_chain(ledger_path)) if ledger_path.exists() else []
    prev_hash = existing[-1]["hash"] if existing else GENESIS_PREV_HASH

    unsigned = {k: v for k, v in entry.items() if k not in ("hash", "sig", "prev_hash")}
    unsigned["prev_hash"] = prev_hash
    signed = sign_entry(unsigned, private)

    errors = validate_audit_entry(signed)
    if errors:
        for err in errors:
            print(f"INVALID  {err}", file=sys.stderr)
        return EXIT_FAIL


    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(signed, sort_keys=True, separators=(",", ":")))
        fh.write("\n")

    print(f"appended {signed['id']}")
    print(f"  prev_hash {signed['prev_hash']}")
    print(f"  hash      {signed['hash']}")
    return EXIT_OK


# --------------------------------------------------------------------------
# dsa
# --------------------------------------------------------------------------


def _dsa_connector():
    """Import the DSA connector lazily.

    ``ingestion/`` is not part of the installed ``esp`` package, so the
    import is done at call time and the repo root is put on ``sys.path``
    first. That keeps ``espctl`` usable from a checkout without making
    the connector a hard dependency of the package.
    """
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from ingestion.dsa import connector

    return connector


def cmd_dsa_convert(args: argparse.Namespace) -> int:
    connector = _dsa_connector()
    statements = list(connector.read_statements(args.input))
    entries = list(connector.convert(statements))
    skipped = len(statements) - len(entries)

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    written = connector.write_entries(out, entries)

    print(f"converted {written} statement(s) to {out}")
    if skipped:
        print(f"skipped {skipped} statement(s) with no uuid or timestamp", file=sys.stderr)
    return EXIT_OK


def cmd_dsa_fetch(args: argparse.Namespace) -> int:
    connector = _dsa_connector()
    try:
        statements = connector.fetch(limit=args.limit)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_FAIL

    entries = list(connector.convert(statements))
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    written = connector.write_entries(out, entries)

    print(f"fetched {len(statements)} statement(s), wrote {written} entry/entries to {out}")
    return EXIT_OK


# --------------------------------------------------------------------------
# serve
# --------------------------------------------------------------------------


def cmd_serve(args: argparse.Namespace) -> int:

    import uvicorn

    from esp.api import create_app

    app = create_app(
        db_path=args.db,
        signing_key_path=args.signing_key,
        public_key_path=args.public_key,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return EXIT_OK


# --------------------------------------------------------------------------
# parser
# --------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="espctl",
        description="ESP — Epistemic Sovereignty Protocol command line",
    )
    parser.add_argument("--version", action="version", version=f"espctl {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    # validate
    p = sub.add_parser("validate", help="schema-validate records")
    p.add_argument("path", help="a .json record or a .jsonl file")
    p.add_argument(
        "--schema",
        choices=("ad", "audit"),
        default="ad",
        help="which schema to validate against (default: ad)",
    )
    p.set_defaults(func=cmd_validate)

    # policy
    p = sub.add_parser("policy", help="check records against the policy baseline")
    p.add_argument("path", help="a .json record or a .jsonl file")
    p.set_defaults(func=cmd_policy)

    # hash
    p = sub.add_parser("hash", help="print the canonical hash of a record")
    p.add_argument("path", help="a .json record or a .jsonl file")
    p.set_defaults(func=cmd_hash)

    # keygen
    p = sub.add_parser("keygen", help="generate an Ed25519 keypair")
    p.add_argument("--private", default="data/demo/esp-dev.key")
    p.add_argument("--public", default="data/demo/esp-dev.pub")
    p.add_argument("--force", action="store_true", help="overwrite an existing key")
    p.set_defaults(func=cmd_keygen)

    # ledger
    ledger = sub.add_parser("ledger", help="audit ledger operations")
    ledger_sub = ledger.add_subparsers(dest="ledger_command", required=True)

    p = ledger_sub.add_parser("verify", help="verify a ledger file offline")
    p.add_argument("ledger", help="path to a ledger .jsonl file")
    p.add_argument("--public-key", required=True, help="path to an Ed25519 public key")
    p.add_argument("--json", action="store_true", help="emit the report as JSON")
    p.set_defaults(func=cmd_ledger_verify)

    p = ledger_sub.add_parser("append", help="append a signed entry to a ledger file")
    p.add_argument("ledger", help="path to a ledger .jsonl file")
    p.add_argument("entry", help="path to the entry .json file")
    p.add_argument("--signing-key", required=True, help="path to an Ed25519 private key")
    p.set_defaults(func=cmd_ledger_append)

    # dsa
    dsa = sub.add_parser("dsa", help="DSA Transparency Database connector")
    dsa_sub = dsa.add_subparsers(dest="dsa_command", required=True)

    p = dsa_sub.add_parser(
        "convert", help="map a DSA statements-of-reason JSONL file to audit entries"
    )
    p.add_argument("input", help="path to a DSA statements .jsonl file")
    p.add_argument("--out", required=True, help="path to write audit entries .jsonl")
    p.set_defaults(func=cmd_dsa_convert)

    p = dsa_sub.add_parser(
        "fetch", help="fetch statements of reason from the public DSA API"
    )
    p.add_argument("--limit", type=int, default=100, help="number of statements to fetch")
    p.add_argument("--out", required=True, help="path to write audit entries .jsonl")
    p.set_defaults(func=cmd_dsa_fetch)

    # serve

    p = sub.add_parser("serve", help="run the API and dashboard")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", default=None, help="SQLite database path")
    p.add_argument("--signing-key", default=None, help="Ed25519 private key path")
    p.add_argument("--public-key", default=None, help="Ed25519 public key path")
    p.add_argument("--log-level", default="info")
    p.set_defaults(func=cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
