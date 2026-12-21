# Casa Fjib data-quality report

Release `v1-ff5c0e8c266e` was produced by `src/data/clean_dataset.py` from the canonical Casablanca places and events files. The raw inputs remain unchanged.

## Profile

- 4,946 place rows and 6 event rows were inspected.
- 4,928 places and 6 events passed strict Pydantic validation.
- 16 place rows were rejected as supplier records, malformed records, or damaged text.
- 2 near-duplicate place entities were quarantined. Exact duplicate source rows were also checked.
- Place coordinates are constrained to Greater Casablanca. Prices are non-negative and ordered. Verified opening hours require a non-empty hours value.
- The source profile found 3 replacement characters in place data. Rows containing replacement characters, control characters, or common mojibake patterns are rejected.

## Missingness that remains explicit

The catalog retains missing values rather than fabricating them. In the source place table, 4,839 rows have no opening hours, 4,621 have no Arabic name, 3,618 have no website, 1,951 have no phone number, 787 have no address, and 4,941 have no fee. UI and assistant responses say when a requested fact is unavailable.

## Release and split checks

The release contains `train`, `validation`, and `test` JSONL files, a manifest with SHA-256 hashes, rejected records, and a `CURRENT` pointer. Same-name entity groups are kept in one split, so a branch cannot leak between training and evaluation. Retrieval verifies each file against the manifest before loading it.

The machine-readable source inventory and rejection reasons are in `data/processed/v1-ff5c0e8c266e/quality_report.json` and `rejected_records.json`.
