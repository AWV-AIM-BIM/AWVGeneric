# QA Report — awvgeneric

> GENERATED FILE — produced by `code_quality/scripts/qa_report.py`.
> Do not edit by hand; edit the thresholds in the script instead.

Generated: 2026-12-04 · commit `a97daf0`

## Thresholds (gate)

| Metric | Threshold | Current | Status |
|---|---|---|---|
| ruff issues | ≤ 0 | 13 | 🔴 |
| files needing `ruff format` | ≤ 0 | 8 | 🔴 |
| mypy errors | ≤ 0 | 421 | 🔴 |
| test coverage (lines, owned code) | ≥ 80.0 | 33.2 % | 🔴 |
| test coverage (branches, owned code) | ≥ 75.0 | 3.4 % | 🔴 |
| max CRAP score | ≤ 6.0 | 123.9 | 🔴 |
| max cyclomatic complexity | ≤ 6 | 11 | 🔴 |
| bandit HIGH issues | ≤ 0 | 0 | 🟢 |
| dead code items | ≤ 0 | 4 | 🔴 |
| pip-audit vulnerabilities | ≤ 0 | 0 | 🟢 |
| god classes | ≤ 0 | 5 | 🔴 |
| files radon cannot parse | ≤ 0 | 0 | 🟢 |
| manual conventions | ≤ 0 | 1 | 🔴 |
| import cycles/architecture | ≤ — | not enabled | ⚪ |

## Tools not available

The metrics of these tools are **not measured**: a missing tool reports 0 findings, which looks like a clean run. Install them before trusting the numbers above.

- `lint-imports`

## Coverage split — generated vs hand-written

The gate above measures the **hand-written** code: that is the code a refactor touches. The whole package — generated model included — covers 33.2 % of the lines and 3.4 % of the branches. The generated model lifts the headline number and would hide the gap in the code we own.

| Code | Statements | Line % | Branches | Branch % |
|---|---:|---:|---:|---:|
| generated (excluded) | 0 | 0.0 % | 0 | 0.0 % |
| hand-written | 2959 | 33.2 % | 800 | 3.4 % |

## Lead refactor target (highest CRAP)

`API/clients/sharepoint.py:808` → `_upload_or_update_file_once` — CRAP **123.9** — complexity **11** — coverage **2.3 %**

Verify with `code_quality/README.md` §7 before touching it: the behaviour must be pinned by a golden-file test first.

## Change hot spots (churn x complexity)

| Score | Commits | Lines changed | Max complexity | File |
|---:|---:|---:|---:|---|
| 30250 | 22 | 2750 | 11 | `API/clients/sharepoint.py` |
| 12582 | 5 | 1398 | 9 | `API/clients/eminfra/EMInfraDomain.py` |
| 6309 | 5 | 701 | 9 | `API/clients/eminfra/AssetService.py` |
| 5957 | 9 | 851 | 7 | `API/clients/eminfra/BestekService.py` |
| 3276 | 8 | 468 | 7 | `API/clients/eminfra/EventService.py` |

## ruff findings per rule

| Rule | Count |
|---|---:|
| `PLR0913` | 5 |
| `PLR0917` | 3 |
| `RUF013` | 2 |
| `TRY003` | 2 |
| `F401` | 1 |

## History

| Date | Coverage % | Branch % | Ruff | MyPy | Max CRAP | Max complexity | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-11-04 | 33.2 | 3.4 | 339 | 467 | 90.0 | 9 | red |
| 2026-11-30 | 33.2 | 3.4 | 437 | 418 | 90.0 | 9 | red |
| 2026-11-30 | 33.2 | 3.4 | 437 | 430 | 90.0 | 9 | red |
| 2026-11-30 | 33.2 | 3.4 | 411 | 430 | 90.0 | 9 | red |
| 2026-12-01 | 33.2 | 3.4 | 310 | 430 | 90.0 | 10 | red |
| 2026-12-01 | 33.2 | 3.4 | 310 | 430 | 90.0 | 10 | red |
| 2026-12-04 | 33.2 | 3.4 | 127 | 428 | 123.8 | 11 | red |
| 2026-12-04 | 33.2 | 3.4 | 54 | 415 | 123.8 | 11 | red |
| 2026-12-04 | 33.2 | 3.4 | 13 | 421 | 123.9 | 11 | red |
| 2026-12-04 | 33.2 | 3.4 | 13 | 421 | 123.9 | 11 | red |
