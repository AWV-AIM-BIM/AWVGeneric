# QA Report — awvgeneric

> GENERATED FILE — produced by `code_quality/scripts/qa_report.py`.
> Do not edit by hand; edit the thresholds in the script instead.

Generated: 2026-12-21 · commit `9e1e795`

## Thresholds (gate)

| Metric | Threshold | Current | Status |
|---|---|---|---|
| ruff issues | ≤ 0 | 0 | 🟢 |
| files needing `ruff format` | ≤ 0 | 0 | 🟢 |
| ty errors | ≤ 0 | 0 | 🟢 |
| test coverage (lines, owned code) | ≥ 80.0 | 46.9 % | 🔴 |
| test coverage (branches, owned code) | ≥ 75.0 | 13.8 % | 🔴 |
| max CRAP score | ≤ 6.0 | 196.0 | 🔴 |
| max cyclomatic complexity | ≤ 6 | 14 | 🔴 |
| bandit HIGH issues | ≤ 0 | 0 | 🟢 |
| dead code items | ≤ 0 | 0 | 🟢 |
| pip-audit vulnerabilities | ≤ 0 | 0 | 🟢 |
| god classes | ≤ 0 | 6 | 🔴 |
| files radon cannot parse | ≤ 0 | 0 | 🟢 |
| manual conventions | ≤ 0 | 0 | 🟢 |
| import cycles/architecture | ≤ 0 | 0 | 🟢 |

## Coverage split — generated vs hand-written

The gate above measures the **hand-written** code: that is the code a refactor touches. The whole package — generated model included — covers 46.9 % of the lines and 13.8 % of the branches. The generated model lifts the headline number and would hide the gap in the code we own.

| Code | Statements | Line % | Branches | Branch % |
|---|---:|---:|---:|---:|
| generated (excluded) | 0 | 0.0 % | 0 | 0.0 % |
| hand-written | 4453 | 46.9 % | 1138 | 13.8 % |

## Lead refactor target (highest CRAP)

`API/clients/sharepoint.py:872` → `_upload_or_update_file_once` — CRAP **196.0** — complexity **14** — coverage **2.4 %**

Verify with `code_quality/README.md` §7 before touching it: the behaviour must be pinned by a golden-file test first.

## Change hot spots (churn x complexity)

| Score | Commits | Lines changed | Max complexity | File |
|---:|---:|---:|---:|---|
| 42994 | 35 | 3071 | 14 | `API/clients/sharepoint.py` |
| 12744 | 7 | 1593 | 8 | `API/clients/davie/client.py` |
| 12440 | 11 | 1555 | 8 | `API/clients/eminfra/EMInfraDomain.py` |
| 9730 | 16 | 973 | 10 | `API/clients/eminfra/BestekService.py` |
| 7520 | 8 | 752 | 10 | `API/clients/eminfra/AssetService.py` |

## History

| Date | Coverage % | Branch % | Ruff | MyPy | Max CRAP | Max complexity | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-12-21 | 33.8 | 10.9 | 0 | 0 | 420.0 | 20 | red |
| 2026-12-21 | 33.8 | 10.9 | 0 | 0 | 210.0 | 14 | red |
| 2026-12-21 | 33.8 | 10.9 | 0 | 0 | 210.0 | 14 | red |
| 2026-12-21 | 33.7 | 10.9 | 0 | 0 | 196.0 | 14 | red |
| 2026-12-21 | 33.7 | 10.9 | 0 | 0 | 196.0 | 14 | red |
| 2026-12-21 | 33.7 | 10.9 | 0 | 0 | 196.0 | 14 | red |
| 2026-12-21 | 46.9 | 13.8 | 0 | 0 | 196.0 | 14 | red |
| 2026-12-21 | 46.9 | 13.8 | 0 | 0 | 196.0 | 14 | red |
| 2026-12-21 | 46.9 | 13.8 | 0 | 0 | 196.0 | 14 | red |
| 2026-12-21 | 46.9 | 13.8 | 0 | 0 | 196.0 | 14 | red |
