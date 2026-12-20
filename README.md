**GitHub repository:** https://github.com/075094-NS/075094_Nirvan-Sehgal_Assignment-1

# 075094_Nirvan Sehgal_Assignment 1

## Submission contents
| Item | Where |
| --- | --- |
| GitHub repository link | https://github.com/075094-NS/075094_Nirvan-Sehgal_Assignment-1 |
| Project report (PDF) | `075094_Nirvan Sehgal_Assignment 1_Report.pdf` (Word: `075094_Nirvan Sehgal_Assignment 1_Report.docx`) |
| One-page summary (for the hard copy) | `075094_Nirvan Sehgal_Assignment 1_Summary.pdf` (Word: `075094_Nirvan Sehgal_Assignment 1_Summary.docx`) |
| Dashboard (MongoDB Atlas Charts, public, no login needed) | https://charts.mongodb.com/charts-project-0-tfthsic/public/dashboards/f9c42fde-945a-45d5-bad1-d40445ae90ff |
| Dashboard screenshot | `dashboard/atlas_charts_dashboard_assignment1.jpg` |
| Data loaded into Atlas for the dashboard | `mongo/04_atlas_load_and_dashboard_data.js` (database `cityreads_library`) |
| Scripts, data and query outputs | `scripts/`, `data/`, `mongo/`, `outputs/` (details below) |

**Dashboard:** 7 charts: loans by status, fines by member type, loans by genre, data quality raw vs clean, loans and late returns by month, total fines (INR 10,515), loans overdue (53). The `dash_*` collections are built in Atlas with the same aggregation pipelines as the assignment scripts, so every number on the dashboard equals the number in the report.

---

# 075094 Nirvan Sehgal – Assignment 1 DBMS (MongoDB Basics & Data Preparation)

Domain: **CityReads Community Library, Pune** (synthetic dataset – no real people or books).

## Folder contents

| Path | What it is |
| --- | --- |
| `scripts/generate_data.py` | Reproducible generator for the raw dataset (seed 2025) |
| `scripts/clean_data.py` | Validation checks, cleaning steps C01–C24, re-validation |
| `data/raw/` | Raw export (with data-entry problems) + `generation_manifest.json` |
| `data/clean/` | Cleaned data in MongoDB Extended JSON |
| `data/rejected/` | Loans with broken references (kept, not deleted) |
| `outputs/` | `validation_before.csv`, `validation_after.csv`, `cleaning_log.csv`, `reconciliation.txt` |
| `mongo/01_setup_and_load.js` | Creates collections, `$jsonSchema` validators, indexes; inserts raw + clean data |
| `mongo/02_validation_checks.js` | Same checks inside MongoDB, raw vs clean |
| `mongo/03_queries.js` | Filters, projections, sorting, counts, relationship-aware `$lookup` queries |

## How to run (from this folder)

Requirements: Python 3.9+, MongoDB 5.0+ running locally, mongosh.

```bash
python scripts/generate_data.py
python scripts/clean_data.py
mongosh --quiet --file mongo/01_setup_and_load.js
mongosh --quiet --file mongo/02_validation_checks.js
mongosh --quiet --file mongo/03_queries.js
```

To connect to a server other than `localhost:27017`, add the connection string, e.g.
`mongosh "mongodb://host:27017" --quiet --file mongo/01_setup_and_load.js`.

## Expected record counts

| Collection | Raw | Clean |
| --- | --- | --- |
| members | 156 | 150 |
| books | 203 | 200 |
| loans | 1,110 | 1,089 (+ 11 rejected) |

Each mongosh script saves its own output in `outputs/` (`01_setup_output.txt`, `02_validation_output.txt`, `query_output.txt`).
On Windows you can also double-click `run_all.bat`, or in MongoDB Compass's shell run:
`load('C:/Users/<you>/Documents/075094 Nirvan Sehgal assignment 1 DBMS/mongo/01_setup_and_load.js')` (then 02 and 03).

---
AI use: drafted with the help of Claude (Anthropic); I ran every script and checked every result.
