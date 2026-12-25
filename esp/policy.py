"""The ESP policy baseline, as executable checks.

This module is the machine-readable form of ``legal/policy/esp-policy.md``.
The policy document says:

- Mandatory public registry for paid political content.
- Disclosure fields: payer, publisher, creative hash, spend, dates,
  jurisdiction, targeting, funding chain.
- No microtargeting below N=1000 or on protected categories.
- Quarterly algorithmic transparency reports by platforms.
- Researcher API access with privacy safeguards.

The first three are checkable against a single record and are enforced
here. The last two are obligations on platforms and on the API surface,
not properties of a record, and are therefore out of scope for this module
(see ``docs/adr/0001-pivot-to-working-prototype.md``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

#: Minimum cohort size for any targeted political content.
#: From ``legal/policy/esp-policy.md``: "No microtargeting below N=1000".
MIN_COHORT_SIZE = 1000

#: Targeting parameter keys that are never acceptable, in any spelling.
#: These are the special categories of personal data under GDPR Art. 9,
#: plus the categories the ESP manifesto names explicitly.
PROTECTED_ATTRIBUTE_KEYS = frozenset(
    {
        "race",
        "ethnicity",
        "ethnic_origin",
        "religion",
        "religious_beliefs",
        "sexual_orientation",
        "sex_life",
        "health",
        "health_data",
        "disability",
        "political_opinion",
        "political_opinions",
        "political_affiliation",
        "trade_union",
        "trade_union_membership",
        "genetic_data",
        "biometric_data",
        "immigration_status",
        "criminal_record",
    }
)

#: Substrings that mark a targeting key as a protected attribute even when
#: the exact key is not in the set above (e.g. ``user_religion``).
PROTECTED_ATTRIBUTE_SUBSTRINGS = (
    "religio",
    "ethnic",
    "sexual",
    "health",
    "disab",
    "politic",
    "union",
    "genetic",
    "biometric",
    "race",
    "racial",
)

#: Fields the policy baseline requires to be disclosed. The JSON Schema
#: already requires these; the policy check exists so that a record which
#: somehow bypasses schema validation still cannot be accepted.
REQUIRED_DISCLOSURE_FIELDS = (
    "payer",
    "publisher",
    "creative",
    "spend",
    "time",
    "jurisdiction",
    "targeting",
)


@dataclass(frozen=True)
class Violation:
    """A single policy violation, with enough context to act on it."""

    code: str
    field: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "field": self.field, "message": self.message}


@dataclass
class PolicyResult:
    violations: list[Violation] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "violations": [v.as_dict() for v in self.violations],
        }


def _is_protected_key(key: str) -> bool:
    normalised = key.strip().lower().replace("-", "_").replace(" ", "_")
    if normalised in PROTECTED_ATTRIBUTE_KEYS:
        return True
    return any(sub in normalised for sub in PROTECTED_ATTRIBUTE_SUBSTRINGS)


def check_political_ad(record: dict[str, Any]) -> PolicyResult:
    """Check one political ad record against the ESP policy baseline."""
    result = PolicyResult()

    # 1. Required disclosure fields.
    for field_name in REQUIRED_DISCLOSURE_FIELDS:
        if field_name not in record or record[field_name] in (None, "", {}, []):
            result.violations.append(
                Violation(
                    code="missing_disclosure_field",
                    field=field_name,
                    message=f"required disclosure field '{field_name}' is missing or empty",
                )
            )

    # 2. Cohort floor: no microtargeting below N=1000.
    targeting = record.get("targeting")
    if isinstance(targeting, dict):
        cohort_size = targeting.get("cohort_size")
        if isinstance(cohort_size, int) and cohort_size < MIN_COHORT_SIZE:
            result.violations.append(
                Violation(
                    code="cohort_below_floor",
                    field="targeting.cohort_size",
                    message=(
                        f"cohort_size {cohort_size} is below the policy floor of "
                        f"{MIN_COHORT_SIZE} (no microtargeting below N={MIN_COHORT_SIZE})"
                    ),
                )
            )

        # 3. Protected attributes must not appear in targeting parameters.
        parameters = targeting.get("parameters")
        if isinstance(parameters, dict):
            for key in parameters:
                if _is_protected_key(str(key)):
                    result.violations.append(
                        Violation(
                            code="protected_attribute_targeting",
                            field=f"targeting.parameters.{key}",
                            message=(
                                f"targeting parameter '{key}' is a protected attribute "
                                "and may not be used for political targeting"
                            ),
                        )
                    )

        # 4. The record must affirm that protected attributes were excluded.
        if targeting.get("protected_attributes_excluded") is False:
            result.violations.append(
                Violation(
                    code="protected_attributes_not_excluded",
                    field="targeting.protected_attributes_excluded",
                    message=(
                        "targeting.protected_attributes_excluded is false; the policy "
                        "baseline requires protected attributes to be excluded"
                    ),
                )
            )

    return result


def check_records(records: list[dict[str, Any]]) -> list[tuple[int, Violation]]:
    """Check many records; returns (index, violation) pairs."""
    out: list[tuple[int, Violation]] = []
    for i, record in enumerate(records):
        for violation in check_political_ad(record).violations:
            out.append((i, violation))
    return out
