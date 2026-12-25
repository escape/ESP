"""Ed25519 hash-chained audit ledger.

Design
------
- An entry is a JSON object. Its hash is
  ``sha256(JCS(entry without "hash" and "sig"))`` where JCS is RFC 8785
  JSON Canonicalization Scheme. Canonicalization is what makes the hash
  reproducible by a third party in any language.
- The signature is Ed25519 over the same canonical bytes.
- ``prev_hash`` links each entry to the previous one. The genesis entry
  uses 32 zero bytes.
- Verification is offline: it needs only the entries and a public key.

This is the part of ESP that has to be independently checkable. A
verifier that trusts the server is not a verifier.
"""

from __future__ import annotations

import base64
import hashlib
import json
import pathlib
from dataclasses import dataclass
from typing import Any, Iterable, Iterator

import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

GENESIS_PREV_HASH = "0" * 64

#: Fields that are excluded from the hash and signature payload.
_UNSIGNED_FIELDS = ("hash", "sig")


def canonical_bytes(entry: dict[str, Any]) -> bytes:
    """RFC 8785 canonical JSON bytes of an entry, minus hash and sig."""
    payload = {k: v for k, v in entry.items() if k not in _UNSIGNED_FIELDS}
    return rfc8785.dumps(payload)


def entry_hash(entry: dict[str, Any]) -> str:
    """SHA-256 of the canonical bytes, hex encoded."""
    return hashlib.sha256(canonical_bytes(entry)).hexdigest()


# --------------------------------------------------------------------------
# Keys
# --------------------------------------------------------------------------


def generate_keypair() -> tuple[Ed25519PrivateKey, Ed25519PublicKey]:
    private = Ed25519PrivateKey.generate()
    return private, private.public_key()


def private_key_to_pem(private: Ed25519PrivateKey) -> bytes:
    return private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def public_key_to_pem(public: Ed25519PublicKey) -> bytes:
    return public.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def load_private_key(path: str | pathlib.Path) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(
        pathlib.Path(path).read_bytes(), password=None
    )
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError(f"{path}: not an Ed25519 private key")
    return key


def load_public_key(path: str | pathlib.Path) -> Ed25519PublicKey:
    key = serialization.load_pem_public_key(pathlib.Path(path).read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError(f"{path}: not an Ed25519 public key")
    return key


def write_keypair(
    private_path: str | pathlib.Path, public_path: str | pathlib.Path
) -> None:
    private, public = generate_keypair()
    pathlib.Path(private_path).write_bytes(private_key_to_pem(private))
    pathlib.Path(public_path).write_bytes(public_key_to_pem(public))


# --------------------------------------------------------------------------
# Signing
# --------------------------------------------------------------------------


def sign_entry(entry: dict[str, Any], private: Ed25519PrivateKey) -> dict[str, Any]:
    """Return a copy of ``entry`` with ``hash`` and ``sig`` filled in."""
    signed = {k: v for k, v in entry.items() if k not in _UNSIGNED_FIELDS}
    digest = entry_hash(signed)
    signature = private.sign(canonical_bytes(signed))
    signed["hash"] = digest
    signed["sig"] = base64.b64encode(signature).decode("ascii")
    return signed


def verify_entry_signature(entry: dict[str, Any], public: Ed25519PublicKey) -> bool:
    """Check that ``entry['sig']`` is a valid signature over the entry."""
    try:
        signature = base64.b64decode(entry["sig"], validate=True)
    except (KeyError, ValueError):
        return False
    try:
        public.verify(signature, canonical_bytes(entry))
    except InvalidSignature:
        return False
    return True


# --------------------------------------------------------------------------
# Chain verification
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ChainProblem:
    index: int
    entry_id: str
    code: str
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "entry_id": self.entry_id,
            "code": self.code,
            "message": self.message,
        }


@dataclass
class ChainReport:
    entries: int
    problems: list[ChainProblem]

    @property
    def ok(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "entries": self.entries,
            "problems": [p.as_dict() for p in self.problems],
        }


def verify_chain(
    entries: Iterable[dict[str, Any]], public: Ed25519PublicKey
) -> ChainReport:
    """Walk a chain and check every link, hash and signature.

    Returns a report naming the first problem per entry. An empty problem
    list means the chain is intact under ``public``.
    """
    problems: list[ChainProblem] = []
    expected_prev = GENESIS_PREV_HASH
    count = 0

    for index, entry in enumerate(entries):
        count += 1
        entry_id = str(entry.get("id", "<missing id>"))

        # 1. The link to the previous entry.
        if entry.get("prev_hash") != expected_prev:
            problems.append(
                ChainProblem(
                    index=index,
                    entry_id=entry_id,
                    code="prev_hash_mismatch",
                    message=(
                        f"prev_hash is {entry.get('prev_hash')!r}, expected "
                        f"{expected_prev!r}"
                    ),
                )
            )

        # 2. The entry's own hash.
        recomputed = entry_hash(entry)
        if entry.get("hash") != recomputed:
            problems.append(
                ChainProblem(
                    index=index,
                    entry_id=entry_id,
                    code="hash_mismatch",
                    message=(
                        f"stored hash {entry.get('hash')!r} does not match "
                        f"recomputed {recomputed!r} — the entry was modified"
                    ),
                )
            )

        # 3. The signature.
        if not verify_entry_signature(entry, public):
            problems.append(
                ChainProblem(
                    index=index,
                    entry_id=entry_id,
                    code="signature_invalid",
                    message="signature does not verify under the supplied public key",
                )
            )

        expected_prev = recomputed

    return ChainReport(entries=count, problems=problems)


# --------------------------------------------------------------------------
# JSONL helpers
# --------------------------------------------------------------------------


def read_chain(path: str | pathlib.Path) -> Iterator[dict[str, Any]]:
    with pathlib.Path(path).open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {exc}") from exc


def write_chain(path: str | pathlib.Path, entries: Iterable[dict[str, Any]]) -> None:
    with pathlib.Path(path).open("w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, sort_keys=True, separators=(",", ":")))
            fh.write("\n")
