"""DSA Transparency Database → ESP audit ledger connector.

The DSA Transparency Database publishes *statements of reason*: one
platform's justification for one moderation decision. It is a real,
legally mandated, machine-readable stream — and it is **not** a
political advertising registry. It has no payer, no spend, no targeting
and no cohort size.

So this connector maps statements of reason onto **audit ledger
entries**, not onto political ad records. See ``mapping.md`` for the
full field mapping and the list of gaps.

Two entry points:

``convert(statements)``
    Pure function. Takes an iterable of DSA statement dicts and yields
    ESP audit entries. No network, no filesystem. This is what the
    tests exercise.

``fetch(limit, ...)``
    Thin wrapper over the public REST API. The only part that touches
    the network.
"""

from __future__ import annotations

import json
import pathlib
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterable, Iterator

#: Public REST endpoint for statements of reason.
DSA_API = "https://transparency.dsa.ec.europa.eu/api/v1/statements-of-reasons"

#: Recorded in every imported entry so a verifier can see that
#: ``cohort.size`` and ``score`` are placeholders, not measurements.
GAP_NOTE = (
    "dsa-import: cohort.size and score are not present in the DSA "
    "Transparency Database; set to 0. Do not read them as measurements."
)

#: DSA decision fields, in the order we prefer them.
_DECISION_FIELDS = (
    "decision_visibility",
    "decision_ground",
    "decision_monetary",
    "decision_provision",
)


def _as_text(value: Any) -> str:
    """Flatten a DSA field to a string.

    The API returns some fields as a bare string and others as a list
    (``territorial_scope`` is a list of country codes). Both must end up
    as a single string, because the audit ledger schema types these
    fields as strings.
    """
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return ",".join(str(v) for v in value)
    return ""


def _first_present(statement: dict[str, Any], keys: Iterable[str]) -> str:
    for key in keys:
        text = _as_text(statement.get(key))
        if text:
            return text
    return "unspecified"



def _normalise_time(value: Any) -> str:
    """Return an RFC 3339 UTC timestamp.

    The DSA API returns ISO 8601 strings, sometimes with an offset and
    sometimes without a timezone. The audit ledger schema requires
    ``date-time``, so a naive timestamp is given a ``Z`` suffix rather
    than being silently accepted as local time.
    """
    if not isinstance(value, str) or not value.strip():
        # The schema requires a date-time; an entry without one is not
        # importable. Callers filter these out before conversion.
        raise ValueError("statement has no application_date")
    text = value.strip()
    if text.endswith("Z") or "+" in text[10:] or "-" in text[10:]:
        return text
    return text + "Z"


def convert_statement(statement: dict[str, Any]) -> dict[str, Any]:
    """Map one DSA statement of reason to one ESP audit ledger entry.

    Raises ``ValueError`` if the statement has no usable identifier or
    timestamp — those two fields cannot be invented.
    """
    uuid = statement.get("uuid") or statement.get("id")
    if not isinstance(uuid, str) or not uuid.strip():
        raise ValueError("statement has no uuid")

    event_time = _normalise_time(statement.get("application_date"))

    content_type = _as_text(statement.get("content_type")) or "unknown"
    platform = _as_text(statement.get("platform_name")) or _as_text(statement.get("platform")) or "unknown"
    scope = _as_text(statement.get("territorial_scope")) or _as_text(statement.get("territory")) or "unspecified"

    return {
        "id": f"dsa_{uuid.strip()}",
        "event_time": event_time,
        "system": platform,
        "content_ref": f"dsa:{content_type}:{uuid.strip()}",
        "cohort": {
            # A territorial scope is not a cohort. It is recorded as a
            # descriptor only; the size is a documented placeholder.
            "size": 0,
            "descriptor": scope,
        },
        "rule": _first_present(statement, _DECISION_FIELDS),
        # No score exists in the DSA database. Zero, and flagged.
        "score": 0.0,
        "notes": GAP_NOTE,
        # The chain owns these two. They are present as empty strings so
        # the entry validates against the audit ledger schema on its own;
        # `espctl ledger append` strips and replaces them with the real
        # prev_hash and signature.
        "prev_hash": "",
        "sig": "",
    }



def convert(statements: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """Convert many statements, skipping ones that cannot be mapped.

    A statement without a uuid or a timestamp is skipped rather than
    guessed at. The count of skipped records is the caller's to report.
    """
    for statement in statements:
        try:
            yield convert_statement(statement)
        except ValueError:
            continue


def read_statements(path: str | pathlib.Path) -> Iterator[dict[str, Any]]:
    """Read a DSA bulk-download JSONL file."""
    with pathlib.Path(path).open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{lineno}: invalid JSON: {exc}") from exc


def write_entries(path: str | pathlib.Path, entries: Iterable[dict[str, Any]]) -> int:
    """Write audit entries as JSONL. Returns the number written."""
    count = 0
    with pathlib.Path(path).open("w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry, sort_keys=True, separators=(",", ":")))
            fh.write("\n")
            count += 1
    return count


def fetch(
    limit: int = 100,
    *,
    api: str = DSA_API,
    timeout: float = 30.0,
) -> list[dict[str, Any]]:
    """Fetch a page of statements of reason from the public REST API.

    This is the only function here that touches the network. It is a
    thin wrapper: no retries, no pagination, no caching. A production
    importer would add those; a prototype should not pretend to have
    them.
    """
    query = urllib.parse.urlencode({"page": 0, "size": limit})
    url = f"{api}?{query}"
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "esp-dsa-connector/0.2"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        raise RuntimeError(f"could not reach the DSA Transparency Database: {exc}") from exc

    # The API wraps results in a ``content`` list; a bulk download is a
    # bare list. Accept both.
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("content", "results", "data"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    raise RuntimeError("unexpected response shape from the DSA Transparency Database")
