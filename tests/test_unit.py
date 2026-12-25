"""Logic tests on small hand-written fixtures (not real data)."""
import json

import pandas as pd
import pytest

from phi_deid_checker import column_hints, mask_value, scan_column, scan_table
from phi_deid_checker.cli import main
from phi_deid_checker.rules import VALUE_RULES, hint_verified_safe

RULES = {r.rule_id: r for r in VALUE_RULES}


def hit(rule_id, value, hints=()):
    return RULES[rule_id].matcher(value, set(hints))


def test_column_hints_split_snake_and_camel_case():
    assert column_hints("PatientZipCode") == {"zip"}
    assert column_hints("zip_code_3_digits") == {"zip"}
    assert column_hints("DOB") == {"date"}
    assert column_hints("first_name") == {"name"}
    assert column_hints("birth_weight") == set()
    assert column_hints("patient_disposition") == set()
    assert column_hints("fax_number") == {"fax"}


def test_phone_needs_separators_unless_column_is_phone_named():
    assert hit("phone", "409-555-0100")
    assert hit("phone", "(409) 555-0100")
    assert hit("phone", "call 409.555.0100 after 5")
    assert not hit("phone", "4095550100")
    assert hit("phone", "4095550100", {"phone"})
    assert not hit("phone", "51,514.62")


def test_ssn_rejects_invalid_area_group_serial():
    assert hit("ssn", "123-45-6789")
    assert not hit("ssn", "000-45-6789")
    assert not hit("ssn", "666-45-6789")
    assert not hit("ssn", "900-45-6789")
    assert not hit("ssn", "123-00-6789")
    assert not hit("ssn", "123-45-0000")
    assert not hit("ssn", "123456789")
    assert hit("ssn", "123456789", {"ssn"})


def test_full_date_formats_and_year_only():
    for value in ["2022-03-15", "3/15/2022", "03-15-22", "March 15, 2022", "15 Mar 2022"]:
        assert hit("full_date", value), value
    for value in ["2022", "COVID-19", "120 +", "51,514.62"]:
        assert not hit("full_date", value), value
    assert not hit("full_date", "20220315")
    assert hit("full_date", "20220315", {"date"})


def test_zip_rules():
    assert hit("zip", "77701", {"zip"})
    assert hit("zip", "777012437", {"zip"})
    assert hit("zip", "77701-2437", {"zip"})
    assert not hit("zip", "777", {"zip"})
    assert not hit("zip", "77701")          # a bare 5-digit number is not assumed to be a ZIP
    assert hit("zip", "77701-2437")         # ZIP+4 shape is recognised anywhere
    assert hit("zip3_restricted", "036", {"zip"})
    assert not hit("zip3_restricted", "104", {"zip"})
    assert not hit("zip3_restricted", "036")


def test_age_over_89_only_in_age_columns():
    assert hit("age_over_89", "92", {"age"})
    assert not hit("age_over_89", "89", {"age"})
    assert not hit("age_over_89", "70 or Older", {"age"})
    assert not hit("age_over_89", "50 to 69", {"age"})
    assert not hit("age_over_89", "92")


def test_email_url_ip():
    assert hit("email", "contact: a.b@example.org")
    assert not hit("email", "a at example.org")
    assert hit("url", "see https://example.org/x")
    assert hit("url", "www.example.org")
    assert hit("ip", "from 192.168.10.5 port 22")
    assert not hit("ip", "999.1.1.1")
    assert not hit("ip", "51,514.62")


def test_street_address_shapes():
    for value in ["517 GASLIGHT BLVD", "P.O. BOX 123", "3701 HWY 73", "2501 N US 69",
                  "105 N 11TH ST"]:
        assert hit("street_address", value), value
    for value in ["STE 330", "MAJOR RESPIRATORY INFECTIONS AND INFLAMMATIONS", "Bronx"]:
        assert not hit("street_address", value), value


def test_long_number_defers_to_specific_rules():
    assert hit("long_number", "1083639934")
    assert not hit("long_number", "12345678")
    assert not hit("long_number", "1083639934", {"phone"})
    assert not hit("long_number", "777012437", {"zip"})


def test_mask_value_keeps_shape_only():
    assert mask_value("409-651-6179") == "999-999-9999"
    assert mask_value("12 Elm St") == "99 XXX XX"
    assert len(mask_value("x" * 100)) == 40


def test_hint_verified_safe():
    assert hint_verified_safe("zip", ["104", "OOS", "147"])
    assert not hint_verified_safe("zip", ["104", "10467"])
    assert hint_verified_safe("date", ["2021", "2022"])
    assert not hint_verified_safe("date", ["Q1 2022"])
    assert hint_verified_safe("age", ["18 to 29", "70 or Older"])


def fixture_table():
    """Six hand-written rows; every identifier here is invented."""
    return pd.DataFrame({
        "record": ["1", "2", "3", "4", "5", "6"],
        "phone": ["409-555-0101", "409-555-0102", "", "409-555-0104", "n/a", "409-555-0106"],
        "zip_code": ["77701", "77702", "77703", "77704", "77705", "77706"],
        "visit_date": ["2022-01-05", "2022-01-06", "2022-02-01", "2022-02-02", "2022-03-01",
                       "2022-03-02"],
        "age": ["34", "91", "45", "67", "72", "88"],
        "diagnosis": ["flu", "flu", "asthma", "asthma", "flu", "copd"],
    })


def test_scan_table_fixture_counts_by_hand():
    report = scan_table(fixture_table())
    by = {(f.column, f.rule): f for f in report.findings}
    assert report.status == "FAIL"
    phone = by[("phone", "phone")]
    assert (phone.matches, phone.non_empty, phone.severity) == (4, 5, "fail")
    assert phone.rate == pytest.approx(0.8)
    assert by[("zip_code", "zip")].matches == 6
    assert by[("visit_date", "full_date")].rate == 1.0
    age = by[("age", "age_over_89")]
    assert (age.matches, age.severity) == (1, "fail")       # 1/6 is above the 1% threshold
    assert not report.for_column("diagnosis") and not report.for_column("record")


def test_clean_fixture_passes():
    clean = pd.DataFrame({"zip3": ["777", "776", "777"], "age_group": ["18 to 29"] * 3,
                          "year": ["2022"] * 3, "diagnosis": ["flu", "copd", "flu"]})
    report = scan_table(clean)
    assert report.status == "PASS" and report.findings == []


def test_strict_rules_fail_on_one_match_others_only_review():
    notes = ["routine follow-up"] * 199
    email = scan_column("notes", pd.Series(notes + ["write to a.b@example.org"]))
    assert [(f.rule, f.severity, f.matches) for f in email] == [("email", "fail", 1)]
    phone = scan_column("notes", pd.Series(notes + ["call 409-555-0100"]))
    assert [(f.rule, f.severity) for f in phone] == [("phone", "review")]   # 0.5% < 1%


def test_unique_code_and_name_hint_findings():
    codes = pd.Series([f"MRN{n:06d}" for n in range(30)])
    found = {f.rule: f for f in scan_column("mrn", codes)}
    assert found["unique_code"].severity == "review" and found["unique_code"].matches == 30
    assert found["name_hint:mrn"].category == "H"
    unmatched = scan_column("phone", pd.Series(["ext 12", "ext 13"]))
    assert [f.rule for f in unmatched] == ["name_hint:phone"]
    assert scan_column("phone", pd.Series(["", "  "])) == []


def test_min_rate_validation():
    with pytest.raises(ValueError):
        scan_table(fixture_table(), min_rate=0)


def test_cli_exit_codes_and_json(tmp_path, capsys):
    bad, good = tmp_path / "bad.csv", tmp_path / "good.csv"
    fixture_table().to_csv(bad, index=False)
    pd.DataFrame({"year": ["2022", "2021"], "dx": ["flu", "copd"]}).to_csv(good, index=False)
    assert main(["scan", str(good)]) == 0
    capsys.readouterr()
    assert main(["scan", str(bad), "--format", "json"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "FAIL" and payload["rows"] == 6
    out = tmp_path / "out" / "r.csv"
    assert main(["scan", str(bad), "--format", "csv", "--out", str(out)]) == 2
    assert out.read_text(encoding="utf-8").startswith("column,rule,category")
    assert main(["rules"]) == 0
