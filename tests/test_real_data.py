"""Tests against the vendored real extracts in data/ (see data/SOURCE.md)."""
from pathlib import Path

import pytest

from phi_deid_checker import scan_file

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="module")
def sparcs():
    return scan_file(DATA / "sparcs_2022_deidentified_50k.csv.gz")


@pytest.fixture(scope="module")
def npi():
    return scan_file(DATA / "npi_registry_tx_organizations.csv")


def test_sparcs_shape(sparcs):
    assert sparcs.rows == 50_000 and len(sparcs.columns) == 33


def test_sparcs_has_no_value_pattern_findings(sparcs):
    """Negative case: a published de-identified file must not trip any value rule."""
    assert [f for f in sparcs.findings if f.basis == "value"] == []
    assert sparcs.count("fail") == 0


def test_sparcs_review_flags_are_the_four_facility_columns(sparcs):
    """The only flags are column-name hints on facility-level fields (false positives
    with respect to patient identifiers, reported as such in the README)."""
    assert sparcs.status == "REVIEW"
    assert {(f.column, f.rule) for f in sparcs.findings} == {
        ("facility_name", "name_hint:name"),
        ("hospital_county", "name_hint:county"),
        ("operating_certificate_number", "name_hint:license"),
        ("permanent_facility_id", "name_hint:identifier"),
    }


def test_sparcs_zip_age_and_year_columns_are_accepted(sparcs):
    for column in ("zip_code_3_digits", "age_group", "discharge_year", "length_of_stay"):
        assert sparcs.for_column(column) == []


def test_npi_shape_and_status(npi):
    assert npi.rows == 1_000 and len(npi.columns) == 11
    assert npi.status == "FAIL"


@pytest.mark.parametrize("column,rule,category,min_rate", [
    ("telephone_number", "phone", "D", 0.99),
    ("fax_number", "phone", "E", 0.99),
    ("postal_code", "zip", "B", 0.99),
    ("enumeration_date", "full_date", "C", 0.99),
    ("npi", "long_number", "R", 0.99),
    ("address_1", "street_address", "B", 0.95),
])
def test_npi_identifier_columns_fail(npi, column, rule, category, min_rate):
    """Positive case: public directory fields with real phones, addresses and dates."""
    finding = next(f for f in npi.for_column(column) if f.rule == rule)
    assert finding.severity == "fail" and finding.category == category
    assert finding.rate >= min_rate


def test_npi_fax_rate_uses_non_empty_values_only(npi):
    fax = next(f for f in npi.for_column("fax_number") if f.rule == "phone")
    assert fax.non_empty < npi.rows and fax.matches == fax.non_empty


def test_npi_name_only_columns_are_review_not_fail(npi):
    for column in ("organization_name", "city"):
        severities = {f.severity for f in npi.for_column(column)}
        assert severities == {"review"}
    assert npi.for_column("state") == [] and npi.for_column("taxonomy_description") == []


def test_examples_are_masked(npi):
    for finding in npi.findings:
        for example in finding.examples:
            assert not any(ch.isdigit() and ch != "9" for ch in example)
            assert not any(ch.isalpha() and ch != "X" for ch in example)
