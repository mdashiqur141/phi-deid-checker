# phi-deid-checker

A command-line screen that reads a table (CSV) and points out columns that look like
they hold one of the 18 HIPAA Safe Harbor identifier types, so that an analyst can
catch a phone number, full date, five-digit ZIP code or street address before a
"de-identified" extract is shared. It is meant for analysts and data stewards who
prepare health data extracts. It is a screening aid, **not** a legal determination
that a dataset is de-identified.

## Data

Two real public files are vendored in `data/` and used by the tests
(details and hashes in `data/SOURCE.md`):

| File | Publisher | Role | Rows |
|---|---|---|---|
| `sparcs_2022_deidentified_50k.csv.gz` | New York State Department of Health, SPARCS Hospital Inpatient Discharges (De-Identified) 2022 | Negative case: a published de-identified file | 50,000 |
| `npi_registry_tx_organizations.csv` | CMS NPI Registry, organisation records for three Texas cities | Positive case: a public directory with real phone, fax, address, ZIP+4 and date fields | 1,000 |

The NPI file contains organisations only; person-level fields were dropped. It is not
patient data. It is used because it is a lawful public source of real identifier-shaped
values, which a patient file cannot be.

## Method

Every column is checked two ways.

1. **Column-name hints.** The name is split on punctuation and camelCase and each token
   is looked up (`zip`, `dob`, `phone`, `name`, `county`, `mrn`, ...), giving a
   Safe Harbor category A-R (45 CFR 164.514(b)(2)(i)).
2. **Value patterns.** Every distinct non-empty value is tested against regular
   expressions: email, SSN-shaped values (with invalid area/group/serial numbers
   rejected), US phone/fax numbers, dates that include a month and day, ZIP codes longer
   than three digits, three-digit ZIPs on the restricted list, ages above 89, URLs, IPv4
   addresses, street addresses, and whole-value numbers of nine or more digits.
   A separate check flags columns whose values are code-like and at least 90% distinct.

For each (column, rule) the tool reports `matches / non-empty values`. A rule **fails**
the column when that rate is at least `--min-rate` (default 1%); below that it is a
**review** item. Email and SSN are strict: one match fails. A column whose name suggests
an identifier but whose values match no pattern is a **review** item, unless the values
are positively in a permitted form (ZIP with no four-digit run, ages all 89 or under,
dates that are bare years). Overall status is FAIL, REVIEW or PASS. Example values in
reports are masked (digits to `9`, letters to `X`).

Print the full rule list with `python -m phi_deid_checker rules`.

## Quick start

```
pip install -e .[test]
python scripts/fetch_data.py            # optional: re-download the extracts
python -m phi_deid_checker scan data/sparcs_2022_deidentified_50k.csv.gz
python -m phi_deid_checker scan data/npi_registry_tx_organizations.csv --format json --out out/npi.json
python -m pytest -q
```

Exit code: 0 for PASS (and for REVIEW unless `--fail-on review`), 1 for REVIEW with
`--fail-on review`, 2 for FAIL.

## Results on the real data

Run on 2026-12-25 with the default 1% threshold. 31 tests pass.

**SPARCS de-identified extract (50,000 rows, 33 columns): STATUS REVIEW, 0 fail, 4 review.**
No value pattern matched anywhere in the file. The four review items are all column-name
hints on facility-level fields, i.e. false positives with respect to patient identifiers:

| Column | Rule | Category |
|---|---|---|
| `facility_name` | name hint: name | A |
| `hospital_county` | name hint: county | B |
| `operating_certificate_number` | name hint: licence | K |
| `permanent_facility_id` | name hint: identifier | R |

`zip_code_3_digits`, `age_group` and `discharge_year` were accepted without a finding.
No restricted three-digit ZIP appears in the extract.

**NPI Registry organisations (1,000 rows, 11 columns): STATUS FAIL, 6 fail, 5 review.**

| Column | Rule | Category | Matches / non-empty | Rate | Severity |
|---|---|---|---|---|---|
| `telephone_number` | phone | D | 1,000 / 1,000 | 100.0% | fail |
| `fax_number` | phone | E | 601 / 601 | 100.0% | fail |
| `postal_code` | zip | B | 1,000 / 1,000 | 100.0% | fail |
| `enumeration_date` | full_date | C | 1,000 / 1,000 | 100.0% | fail |
| `npi` | long_number | R | 1,000 / 1,000 | 100.0% | fail |
| `address_1` | street_address | B | 973 / 1,000 | 97.3% | fail |
| `organization_name` | street_address | B | 1 / 1,000 | 0.1% | review |
| `organization_name`, `city`, `address_2`, `npi` | name hints | A, B, B, K | - | - | review |

The 27 unmatched `address_1` values are mostly a house number followed by a street name
with no suffix; the address rule does not recognise those. `state` and
`taxonomy_description` produced no finding.

## Limitations

- Screening aid only. Passing does not mean a dataset meets the Safe Harbor standard or
  the Expert Determination standard; that judgement needs a person, and often counsel.
- Names in free text are not detected. Names are flagged only through column names.
  Photographs, biometric data and device or vehicle identifiers likewise have
  column-name hints only.
- Free-text columns are searched for emails, phones, SSN shapes, dates, URLs, IPs and
  addresses, but nothing here has been measured on clinical notes.
- Patterns are US-centric (US phone, ZIP, SSN and street formats, English month names).
- A bare five-digit number is treated as a ZIP code only when the column name says so,
  and a bare nine- or ten-digit number as an SSN or phone only in a column named for it.
  A mislabelled column can therefore be missed, or reported only as `long_number`.
- The restricted three-digit ZIP list is the Census-2000-based list in HHS guidance and
  should be refreshed against current Census data.
- The 1% threshold and the 90% uniqueness cut-off are untuned defaults.
- Evaluation is limited to two files. Detection rates on the NPI file are for clean,
  consistently formatted directory fields; real exports are messier. The SPARCS extract
  is the first 50,000 rows of the file, not a random sample.
- Column-name hints produce false positives on facility-level columns, as shown above.

## Development note

The initial version of this project was written with AI assistance (Claude, Anthropic)
in December 2026. Review the code and results before relying on them.
