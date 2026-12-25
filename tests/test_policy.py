"""Policy tests — the executable form of legal/policy/esp-policy.md."""

from __future__ import annotations

import copy

from esp.policy import (
    MIN_COHORT_SIZE,
    check_political_ad,
    check_records,
)


def test_sample_ad_satisfies_the_policy(example_ad):
    result = check_political_ad(example_ad)
    assert result.ok is True
    assert result.violations == []


def test_cohort_below_floor_is_a_violation(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["targeting"]["cohort_size"] = MIN_COHORT_SIZE - 1

    result = check_political_ad(bad)
    assert result.ok is False
    assert [v.code for v in result.violations] == ["cohort_below_floor"]


def test_cohort_at_the_floor_is_allowed(example_ad):
    ok = copy.deepcopy(example_ad)
    ok["targeting"]["cohort_size"] = MIN_COHORT_SIZE
    assert check_political_ad(ok).ok is True


def test_protected_attribute_in_parameters_is_a_violation(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["targeting"]["parameters"]["religion"] = "catholic"

    result = check_political_ad(bad)
    assert result.ok is False
    assert any(v.code == "protected_attribute_targeting" for v in result.violations)


def test_protected_attribute_matching_is_case_and_separator_insensitive(example_ad):
    for key in ("Religion", "user-religion", "ETHNICITY", "sexual_orientation"):
        bad = copy.deepcopy(example_ad)
        bad["targeting"]["parameters"][key] = "x"
        result = check_political_ad(bad)
        assert any(
            v.code == "protected_attribute_targeting" for v in result.violations
        ), f"{key} should be rejected"


def test_protected_attributes_excluded_false_is_a_violation(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["targeting"]["protected_attributes_excluded"] = False

    result = check_political_ad(bad)
    assert result.ok is False
    assert any(
        v.code == "protected_attributes_not_excluded" for v in result.violations
    )


def test_missing_disclosure_field_is_a_violation(example_ad):
    bad = copy.deepcopy(example_ad)
    del bad["payer"]

    result = check_political_ad(bad)
    assert result.ok is False
    assert any(
        v.code == "missing_disclosure_field" and v.field == "payer"
        for v in result.violations
    )


def test_empty_disclosure_field_is_a_violation(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["jurisdiction"] = ""

    result = check_political_ad(bad)
    assert any(
        v.code == "missing_disclosure_field" and v.field == "jurisdiction"
        for v in result.violations
    )


def test_check_records_reports_index_and_violation(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["targeting"]["cohort_size"] = 10

    found = check_records([example_ad, bad])
    assert len(found) == 1
    index, violation = found[0]
    assert index == 1
    assert violation.code == "cohort_below_floor"


def test_result_serialises(example_ad):
    bad = copy.deepcopy(example_ad)
    bad["targeting"]["cohort_size"] = 10
    payload = check_political_ad(bad).as_dict()
    assert payload["ok"] is False
    assert payload["violations"][0]["code"] == "cohort_below_floor"
