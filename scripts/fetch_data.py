"""Rebuild the two real-data extracts used by the tests.

1. New York SPARCS Hospital Inpatient Discharges (De-Identified) 2022,
   first 50,000 rows in Socrata `:id` order, all columns.
2. CMS NPI Registry, organisation records (enumeration type NPI-2) for a few
   Texas cities, flattened to one row per organisation. Authorized-official
   and every other individual-person field is dropped before saving.

Usage:  python scripts/fetch_data.py [--out data]

The publishers update these sources, so a re-fetch may not reproduce the
vendored files byte for byte. `data/SOURCE.md` records the hashes of the
files that were actually used.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "data-fetch/1.0"
SPARCS_URL = "https://health.data.ny.gov/resource/5dtw-tffi.csv"
SPARCS_ROWS = 50_000
NPI_URL = "https://npiregistry.cms.hhs.gov/api/"
NPI_CITIES = ["BEAUMONT", "PORT ARTHUR", "GALVESTON", "TYLER"]
NPI_PER_CITY = 400
NPI_TARGET = 1_000
NPI_COLUMNS = [
    "npi", "organization_name", "address_1", "address_2", "city", "state",
    "postal_code", "telephone_number", "fax_number", "taxonomy_description",
    "enumeration_date",
]


def http_get(url: str, timeout: int = 180) -> bytes:
    """GET a URL with the project's User-Agent and return the body."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def write_gzip(path: Path, payload: bytes) -> None:
    """Write gzip with a zero mtime so equal content gives equal bytes."""
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        gz.write(payload)


def fetch_sparcs(out_dir: Path) -> Path:
    """Download the first SPARCS_ROWS rows (all columns) in `:id` order."""
    query = urllib.parse.urlencode({"$limit": SPARCS_ROWS, "$order": ":id"})
    body = http_get(f"{SPARCS_URL}?{query}")
    path = out_dir / "sparcs_2022_deidentified_50k.csv.gz"
    write_gzip(path, body)
    return path


def flatten_org(record: dict) -> dict[str, str]:
    """Keep organisation-level fields only; never person-name fields."""
    basic = record.get("basic", {})
    addresses = record.get("addresses", [])
    location = next((a for a in addresses if a.get("address_purpose") == "LOCATION"),
                    addresses[0] if addresses else {})
    taxonomies = record.get("taxonomies", [])
    primary = next((t for t in taxonomies if t.get("primary")),
                   taxonomies[0] if taxonomies else {})
    return {
        "npi": str(record.get("number", "")),
        "organization_name": basic.get("organization_name", ""),
        "address_1": location.get("address_1", ""),
        "address_2": location.get("address_2", ""),
        "city": location.get("city", ""),
        "state": location.get("state", ""),
        "postal_code": location.get("postal_code", ""),
        "telephone_number": location.get("telephone_number", ""),
        "fax_number": location.get("fax_number", ""),
        "taxonomy_description": primary.get("desc", ""),
        "enumeration_date": basic.get("enumeration_date", ""),
    }


def fetch_npi(out_dir: Path) -> Path:
    """Page through organisation records for each city until NPI_TARGET rows."""
    rows: dict[str, dict[str, str]] = {}
    for city in NPI_CITIES:
        for skip in range(0, NPI_PER_CITY, 200):
            if len(rows) >= NPI_TARGET:
                break
            query = urllib.parse.urlencode({
                "version": "2.1", "enumeration_type": "NPI-2", "state": "TX",
                "city": city, "limit": 200, "skip": skip,
            })
            results = json.loads(http_get(f"{NPI_URL}?{query}")).get("results", [])
            for record in results:
                if record.get("enumeration_type") != "NPI-2":
                    continue
                flat = flatten_org(record)
                if len(rows) < NPI_TARGET:
                    rows.setdefault(flat["npi"], flat)
            time.sleep(0.5)
            if len(results) < 200:
                break
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=NPI_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows.values())
    path = out_dir / "npi_registry_tx_organizations.csv"
    path.write_bytes(buf.getvalue().encode("utf-8"))
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="data", help="output directory")
    args = parser.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for path in (fetch_sparcs(out_dir), fetch_npi(out_dir)):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"{path.name}  {path.stat().st_size} bytes  sha256={digest}")


if __name__ == "__main__":
    main()
