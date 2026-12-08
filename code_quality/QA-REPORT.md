# QA Report — awvgeneric

> GENERATED FILE — produced by `code_quality/scripts/qa_report.py`.
> Do not edit by hand; edit the thresholds in the script instead.

Generated: 2026-12-08 · commit `792fb8a`

## Thresholds (gate)

| Metric | Threshold | Current | Status |
|---|---|---|---|
| ruff issues | ≤ 0 | 0 | 🟢 |
| files needing `ruff format` | ≤ 0 | 1 | 🔴 |
| ty errors | ≤ 0 | 4 | 🔴 |
| test coverage (lines, owned code) | ≥ 80.0 | 33.2 % | 🔴 |
| test coverage (branches, owned code) | ≥ 75.0 | 3.4 % | 🔴 |
| max CRAP score | ≤ 6.0 | 183.9 | 🔴 |
| max cyclomatic complexity | ≤ 6 | 14 | 🔴 |
| bandit HIGH issues | ≤ 0 | 0 | 🟢 |
| dead code items | ≤ 0 | 0 | 🟢 |
| pip-audit vulnerabilities | ≤ 0 | 0 | 🟢 |
| god classes | ≤ 0 | 5 | 🔴 |
| files radon cannot parse | ≤ 0 | 0 | 🟢 |
| manual conventions | ≤ 0 | 1 | 🔴 |
| import cycles/architecture | ≤ 0 | 1 | 🔴 |

## Coverage split — generated vs hand-written

The gate above measures the **hand-written** code: that is the code a refactor touches. The whole package — generated model included — covers 33.2 % of the lines and 3.4 % of the branches. The generated model lifts the headline number and would hide the gap in the code we own.

| Code | Statements | Line % | Branches | Branch % |
|---|---:|---:|---:|---:|
| generated (excluded) | 0 | 0.0 % | 0 | 0.0 % |
| hand-written | 2959 | 33.2 % | 800 | 3.4 % |

## Lead refactor target (highest CRAP)

`API/clients/sharepoint.py:858` → `_upload_or_update_file_once` — CRAP **183.9** — complexity **14** — coverage **4.7 %**

Verify with `code_quality/README.md` §7 before touching it: the behaviour must be pinned by a golden-file test first.

## Change hot spots (churn x complexity)

| Score | Commits | Lines changed | Max complexity | File |
|---:|---:|---:|---:|---|
| 41524 | 31 | 2966 | 14 | `API/clients/sharepoint.py` |
| 12392 | 9 | 1549 | 8 | `API/clients/eminfra/EMInfraDomain.py` |
| 8730 | 12 | 873 | 10 | `API/clients/eminfra/BestekService.py` |
| 7520 | 8 | 752 | 10 | `API/clients/eminfra/AssetService.py` |
| 4761 | 13 | 529 | 9 | `API/clients/eminfra/EventService.py` |

## History

| Date | Coverage % | Branch % | Ruff | Ty | Max CRAP | Max complexity | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-12-08 | 33.2 | 3.4 | 4 | 4 | 183.3 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 4 | 4 | 183.3 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 0 | 4 | 181.4 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 0 | 4 | 183.9 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 0 | 4 | 183.9 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 0 | 4 | 183.9 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 0 | 4 | 183.9 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 0 | 4 | 183.9 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 3 | 4 | 183.9 | 14 | red |
| 2026-12-08 | 33.2 | 3.4 | 0 | 4 | 183.9 | 14 | red |
