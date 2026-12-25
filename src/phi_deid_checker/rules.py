"""Rule list: HIPAA Safe Harbor categories, column-name hints, value patterns.

The categories follow 45 CFR 164.514(b)(2)(i)(A)-(R). The rules are screening
heuristics: a match means "look at this column", not "this is PHI".
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Sequence

SAFE_HARBOR_CATEGORIES: dict[str, str] = {
    "A": "Names",
    "B": "Geographic subdivisions smaller than a state",
    "C": "Dates other than year, and ages over 89",
    "D": "Telephone numbers",
    "E": "Fax numbers",
    "F": "Email addresses",
    "G": "Social Security numbers",
    "H": "Medical record numbers",
    "I": "Health plan beneficiary numbers",
    "J": "Account numbers",
    "K": "Certificate or licence numbers",
    "L": "Vehicle identifiers and serial numbers",
    "M": "Device identifiers and serial numbers",
    "N": "Web URLs",
    "O": "IP addresses",
    "P": "Biometric identifiers",
    "Q": "Full-face photographs and comparable images",
    "R": "Any other unique identifying number, characteristic or code",
}

# Three-digit ZIP prefixes covering 20,000 or fewer people, which Safe Harbor
# requires to be replaced by 000. This is the list in the HHS de-identification
# guidance, derived from Census 2000; it should be refreshed against current
# Census data before being relied on.
RESTRICTED_ZIP3: frozenset[str] = frozenset({
    "036", "059", "063", "102", "203", "556", "692", "790", "821", "823",
    "830", "831", "878", "879", "884", "890", "893",
})

# Column-name token -> hint id.
_TOKEN_HINTS: dict[str, str] = {
    **dict.fromkeys(["name", "firstname", "lastname", "surname", "fname", "lname",
                     "mname", "maiden", "fullname"], "name"),
    **dict.fromkeys(["address", "addr", "street"], "address"),
    **dict.fromkeys(["city", "town", "municipality"], "city"),
    **dict.fromkeys(["county", "precinct", "tract"], "county"),
    **dict.fromkeys(["zip", "zipcode", "postal", "postcode", "postalcode"], "zip"),
    **dict.fromkeys(["latitude", "longitude", "lat", "lon", "lng", "geocode"], "geo"),
    **dict.fromkeys(["date", "dob", "birthdate", "birthday", "datetime",
                     "timestamp", "dt"], "date"),
    "age": "age",
    **dict.fromkeys(["phone", "telephone", "tel", "mobile", "cell"], "phone"),
    "fax": "fax",
    "email": "email",
    **dict.fromkeys(["ssn", "social"], "ssn"),
    "mrn": "mrn",
    **dict.fromkeys(["beneficiary", "mbi", "hicn", "member", "subscriber",
                     "policy"], "beneficiary"),
    **dict.fromkeys(["account", "acct"], "account"),
    **dict.fromkeys(["license", "licence", "certificate", "npi", "dea"], "license"),
    **dict.fromkeys(["vin", "vehicle", "plate"], "vehicle"),
    **dict.fromkeys(["device", "serial", "imei", "mac"], "device"),
    **dict.fromkeys(["url", "website", "web"], "url"),
    **dict.fromkeys(["ip", "ipaddress"], "ip"),
    **dict.fromkeys(["fingerprint", "biometric", "voiceprint"], "biometric"),
    **dict.fromkeys(["photo", "image", "picture"], "photo"),
    **dict.fromkeys(["id", "identifier", "uuid", "guid"], "identifier"),
}

# hint id -> (Safe Harbor category, label used in reports)
HINTS: dict[str, tuple[str, str]] = {
    "name": ("A", "name"),
    "address": ("B", "street address"),
    "city": ("B", "city or town"),
    "county": ("B", "county, precinct or tract"),
    "zip": ("B", "ZIP or postal code"),
    "geo": ("B", "geographic coordinates"),
    "date": ("C", "date"),
    "age": ("C", "age"),
    "phone": ("D", "telephone number"),
    "fax": ("E", "fax number"),
    "email": ("F", "email address"),
    "ssn": ("G", "Social Security number"),
    "mrn": ("H", "medical record number"),
    "beneficiary": ("I", "health plan beneficiary number"),
    "account": ("J", "account number"),
    "license": ("K", "certificate or licence number"),
    "vehicle": ("L", "vehicle identifier"),
    "device": ("M", "device identifier"),
    "url": ("N", "URL"),
    "ip": ("O", "IP address"),
    "biometric": ("P", "biometric identifier"),
    "photo": ("Q", "photograph or image"),
    "identifier": ("R", "identifier or code"),
}

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_SPLIT = re.compile(r"[^A-Za-z0-9]+")


def column_hints(column_name: str) -> set[str]:
    """Return the hint ids suggested by a column name.

    The name is split on punctuation and camelCase boundaries and each token is
    looked up, so `PatientZipCode` and `zip_code_3_digits` both give {"zip"}.
    """
    tokens = [t.lower() for t in _SPLIT.split(_CAMEL.sub("_", column_name)) if t]
    joined = [a + b for a, b in zip(tokens, tokens[1:])]
    return {_TOKEN_HINTS[t] for t in tokens + joined if t in _TOKEN_HINTS}


_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_MON = r"(?:0?[1-9]|1[0-2])"
_STREET_SUFFIX = (
    r"(?:st|street|ave|avenue|av|rd|road|blvd|boulevard|dr|drive|ln|lane|hwy|highway|"
    r"pkwy|parkway|way|ct|court|pl|place|fwy|freeway|loop|cir|circle|trl|trail|ter|"
    r"terrace|sq|square|plz|plaza|expy|expressway|row|pike)"
)

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE = re.compile(r"(?<!\d)(?:\+?1[ .-]?)?(?:\(\d{3}\)\s?|\d{3}[ .-])\d{3}[ .-]\d{4}(?!\d)")
PHONE_BARE = re.compile(r"\+?1?\d{10}")
SSN = re.compile(r"(?<!\d)(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}(?!\d)")
SSN_BARE = re.compile(r"(?!000|666|9\d\d)\d{3}(?!00)\d{2}(?!0000)\d{4}")
FULL_DATE = re.compile(
    rf"(?<!\d)(?:19|20)\d{{2}}[-/.]{_MON}[-/.]{_DAY}(?!\d)"
    rf"|(?<!\d){_MON}[-/]{_DAY}[-/](?:19|20)?\d{{2}}(?!\d)"
    rf"|\b{_MONTH}\s+{_DAY},?\s+(?:19|20)\d{{2}}\b"
    rf"|\b{_DAY}[\s-]{_MONTH}[\s-](?:19|20)\d{{2}}\b",
    re.IGNORECASE,
)
COMPACT_DATE = re.compile(r"(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])")
YEAR_ONLY = re.compile(r"(?:19|20)\d{2}")
ZIP_HINTED = re.compile(r"\d{5}(?:-?\d{4})?")
ZIP_PLUS4 = re.compile(r"\d{5}-\d{4}")
FOUR_DIGITS = re.compile(r"\d{4}")
URL = re.compile(r"https?://\S+|\bwww\.[a-z0-9-]+\.[a-z]{2,}", re.IGNORECASE)
IPV4 = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
)
STREET_ADDRESS = re.compile(
    rf"(?<!\w)\d{{1,6}}[A-Za-z]?\s+(?:[A-Za-z0-9.'-]+\s+){{0,4}}{_STREET_SUFFIX}\b"
    r"|(?<!\w)\d{1,6}\s+(?:[nsew]\.?\s+)?(?:fm|cr|sh|ih|us|interstate|route|rt|rte|hwy|highway)\s*-?\d+"
    r"|\bp\.?\s?o\.?\s*box\s+\d+",
    re.IGNORECASE,
)
LONG_NUMBER = re.compile(r"\d{9,}")
ID_LIKE = re.compile(r"(?=.*\d)[A-Za-z0-9_-]{6,}")
INTEGER = re.compile(r"\d+")


def max_integer(value: str) -> int | None:
    """Largest whole number written in a value, e.g. 69 for '50 to 69'."""
    numbers = [int(n) for n in INTEGER.findall(value)]
    return max(numbers) if numbers else None


Matcher = Callable[[str, set[str]], bool]


@dataclass(frozen=True)
class ValueRule:
    """One value-pattern rule applied to every distinct value of a column."""

    rule_id: str
    category: str
    description: str
    matcher: Matcher
    strict: bool = False  # True: a single matching value is a failure


def _phone(value: str, hints: set[str]) -> bool:
    if PHONE.search(value):
        return True
    return bool(hints & {"phone", "fax"}) and PHONE_BARE.fullmatch(value) is not None


def _ssn(value: str, hints: set[str]) -> bool:
    if SSN.search(value):
        return True
    return "ssn" in hints and SSN_BARE.fullmatch(value) is not None


def _full_date(value: str, hints: set[str]) -> bool:
    if FULL_DATE.search(value):
        return True
    return "date" in hints and COMPACT_DATE.fullmatch(value) is not None


def _zip(value: str, hints: set[str]) -> bool:
    if "zip" in hints:
        return ZIP_HINTED.fullmatch(value) is not None
    return ZIP_PLUS4.fullmatch(value) is not None


def _zip3_restricted(value: str, hints: set[str]) -> bool:
    return "zip" in hints and value in RESTRICTED_ZIP3


def _age_over_89(value: str, hints: set[str]) -> bool:
    if "age" not in hints:
        return False
    largest = max_integer(value)
    return largest is not None and 89 < largest <= 130


def _long_number(value: str, hints: set[str]) -> bool:
    if hints & {"phone", "fax", "zip", "ssn"}:
        return False  # already judged by the more specific rule
    return LONG_NUMBER.fullmatch(value) is not None


VALUE_RULES: Sequence[ValueRule] = (
    ValueRule("email", "F", "Email address anywhere in the value",
              lambda v, h: EMAIL.search(v) is not None, strict=True),
    ValueRule("ssn", "G", "SSN-shaped value NNN-NN-NNNN with a valid area/group/serial "
              "(bare 9 digits only in SSN-named columns)", _ssn, strict=True),
    ValueRule("phone", "D", "US telephone or fax number with separators "
              "(bare 10 digits only in phone/fax-named columns)", _phone),
    ValueRule("full_date", "C", "Date with month and day (ISO, US numeric or month name; "
              "compact YYYYMMDD only in date-named columns)", _full_date),
    ValueRule("zip", "B", "ZIP code longer than 3 digits (5 or 9 digits in ZIP-named "
              "columns; NNNNN-NNNN anywhere)", _zip),
    ValueRule("zip3_restricted", "B", "3-digit ZIP on the restricted list "
              "(20,000 or fewer residents; must be 000)", _zip3_restricted),
    ValueRule("age_over_89", "C", "Age above 89 in an age-named column", _age_over_89),
    ValueRule("url", "N", "Web URL anywhere in the value",
              lambda v, h: URL.search(v) is not None),
    ValueRule("ip", "O", "IPv4 address anywhere in the value",
              lambda v, h: IPV4.search(v) is not None),
    ValueRule("street_address", "B", "Street address (number + street suffix, numbered "
              "route, or PO box)", lambda v, h: STREET_ADDRESS.search(v) is not None),
    ValueRule("long_number", "R", "Whole value is a number of 9 or more digits",
              _long_number),
)

# Hints that have a value rule, and the rule that settles them.
HINT_VALUE_RULE: dict[str, str] = {
    "address": "street_address", "zip": "zip", "date": "full_date", "age": "age_over_89",
    "phone": "phone", "fax": "phone", "email": "email", "ssn": "ssn", "url": "url",
    "ip": "ip",
}


def hint_verified_safe(hint: str, values: Sequence[str]) -> bool:
    """True when a hinted column's values are positively in a permitted form.

    ZIP: no value holds four consecutive digits. Age: no value above 89.
    Date: every value is a bare four-digit year.
    """
    if hint == "zip":
        return not any(FOUR_DIGITS.search(v) for v in values)
    if hint == "age":
        return not any((max_integer(v) or 0) > 89 for v in values)
    if hint == "date":
        return all(YEAR_ONLY.fullmatch(v) for v in values)
    return False
