"""Shared pytest fixtures."""

from __future__ import annotations

import json
import pathlib

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SAMPLES = REPO_ROOT / "data" / "samples"


@pytest.fixture
def example_ad() -> dict:
    return json.loads((SAMPLES / "example_ad.json").read_text(encoding="utf-8"))


@pytest.fixture
def example_audit() -> dict:
    return json.loads((SAMPLES / "example_audit.json").read_text(encoding="utf-8"))


@pytest.fixture
def keypair(tmp_path):
    """A throwaway Ed25519 keypair, written to disk."""
    from esp.ledger import write_keypair

    private = tmp_path / "test.key"
    public = tmp_path / "test.pub"
    write_keypair(private, public)
    return private, public


@pytest.fixture
def client(tmp_path, keypair):
    """A TestClient over a fresh database and a throwaway keypair."""
    from fastapi.testclient import TestClient

    from esp.api import create_app

    private, public = keypair
    app = create_app(
        db_path=str(tmp_path / "test.db"),
        signing_key_path=str(private),
        public_key_path=str(public),
    )
    with TestClient(app) as c:
        yield c
