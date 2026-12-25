# Data sources

Retrieved 2026-12-25 with `scripts/fetch_data.py`. Both files are real public data;
nothing in this folder is simulated.

## sparcs_2022_deidentified_50k.csv.gz

- Publisher: New York State Department of Health (Health Data NY)
- Dataset: Hospital Inpatient Discharges (SPARCS De-Identified): 2022, Socrata id `5dtw-tffi`
- Query: `https://health.data.ny.gov/resource/5dtw-tffi.csv?$limit=50000&$order=:id`
- Terms: the dataset's licence field reads "See Terms of Use" (the Health Data NY /
  Open NY terms of use linked from health.data.ny.gov). Attribution: New York State
  Department of Health. Confirm the terms before redistributing this extract.
- Extract: the first 50,000 of 2,103,433 rows in Socrata `:id` order, all 33 columns,
  unmodified, gzip-compressed. Because it is the first block of the file it is
  dominated by New York City facilities and is not a random sample of the state.
- Rows: 50,000 (plus header)
- SHA-256: `ae102f9162da82026853159604d64b7d9de4a24cdadadf1e1eb5f2a3e31595eb`

## npi_registry_tx_organizations.csv

- Publisher: Centers for Medicare & Medicaid Services (CMS), NPI Registry (NPPES)
- Query: `https://npiregistry.cms.hhs.gov/api/?version=2.1&enumeration_type=NPI-2&state=TX&city=<CITY>&limit=200&skip=<0|200>`
  for BEAUMONT, PORT ARTHUR, GALVESTON (in that order, up to 400 records per city,
  stopping at 1,000 unique NPIs).
- Terms: NPPES provider data is disclosed to the public by CMS under the NPPES Data
  Dissemination Notice; it is a U.S. Government work.
- Extract: organisation records only (enumeration type NPI-2). One row per NPI with the
  practice LOCATION address, primary taxonomy description and enumeration date.
  Authorized-official fields and every other individual-person field in the API
  response were dropped before saving. Some organisation names are sole-practitioner
  practices and therefore contain a person's name as part of the legal business name.
  The city column holds the practice location, which is sometimes a neighbouring city.
- Rows: 1,000 (plus header)
- SHA-256: `37fe3f240de2d85bdfafdbac41565111d0dc01ce1985669e24b8c77175a739b1`
