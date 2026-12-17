# Architecture, Technical Debt, Governance & Modernization Strategy

**Course:** SFT7303 — Software Development Management and Reengineering  
**Topic #10:** Automated Regression Testing for Legacy Systems (Establish a Quality Baseline and Improve Testability and Coverage)  
**Target Legacy System:** `waseemnabi08/flask-inventory-management` (Baseline commit `79d184e`, tagged `v1.0.0-legacy-baseline`)

---

## 1. Problem Context, Stakeholders & Objectives

### Business Problem
The Inventory Management System (Flask + SQLite) manages core SMB retail/wholesale operations: products, customers, suppliers, sales, purchases, multi-location stock transfers, employee payroll, and financial/inventory reporting. Because the entire system resides in a single 1,184-LOC monolithic file (`app.py`) with **0 automated tests (0% coverage)**, hardcoded database paths, and no CI/CD quality gates, any defect fix or feature addition risks silent financial corruption (wrong stock quantities, broken SQLite triggers, unvalidated negative transfers) and requires error-prone manual regression verification.

### Stakeholders
| Stakeholder | Role / Interest | Primary Pain Point | Communication Channel & Cadence |
|---|---|---|---|
| **Business Owner / Sponsor** | Revenue accuracy, inventory valuation, low maintenance cost | Silent stock/sales discrepancies; costly downtime during releases | Bi-weekly steering summary & release KPI dashboard |
| **Store & Warehouse Managers** | Accurate stock counts across locations, transfers, low-stock alerts | Broken transfers or negative stock errors after updates | Sprint demo & UAT sign-off |
| **Sales & Purchasing Clerks** | Fast order entry, reliable customer/supplier records | Unexpected HTTP 500 crashes on malformed inputs | Issue tracker / support desk |
| **Engineering / Maintenance Team** | Safe refactoring, fast feedback loops, reproducible builds | Cannot test without mutating production `InventoryDB.db`; 1,184-LOC god file | GitHub PRs, CI status checks, daily standups |
| **Security & Compliance Reviewer** | Credential hygiene, auditability, rollback readiness | Hardcoded `secret_key`, `debug=True` RCE risk, committed DB binaries | Automated SAST (`bandit`) & pre-release audit checklist |

### Measurable Modernization Objectives (Success Criteria)
1. **Quality Baseline Established:** Collect reproducible static analysis (`radon`, `ruff`, `bandit`), DB/template audit, and test coverage metrics on `v1.0.0-legacy-baseline`.
2. **Testability Seams Introduced:** Eliminate import-time DB mutation and hardcoded DB paths via Application Factory (`create_app`), dependency/config injection, and extracted domain services while preserving **100% route/template backwards compatibility**.
3. **Automated Regression Coverage:** Increase automated test coverage from **0% to >= 85%**, covering unit logic, SQLite triggers/constraints, HTTP end-to-end flows, AJAX APIs, and security regressions.
4. **Zero High/Critical Security & Lint Violations:** Reduce `bandit` issues from 2 (1 High, 1 Low) to **0**, and `ruff` issues from 209 (extended) / 7 (default) to **0**.
5. **Automated CI/CD & Rollback Readiness:** Deliver reproducible Docker build + GitHub Actions pipeline enforcing lint, SAST, and coverage >= 85% gates, plus a documented rollback procedure.

---

## 2. Reverse Engineering & Technical Debt Baseline (`v1.0.0-legacy-baseline`)

### As-Is Architecture (Recovered)
```mermaid
flowchart TB
    Browser["Web Browser (Bootstrap 5 + Chart.js)"] -->|"HTTP / AJAX"| Monolith["app.py (1,184 LOC God File)\nGlobal Flask app + Global LoginManager\nImport-time side effect: init_admin()"]
    Monolith -->|"27 used Jinja2 templates\n(+8 unused orphan templates)"| Templates["templates/ (36 HTML files)"]
    Monolith -->|"Hardcoded sqlite3.connect('InventoryDB.db')\nPRAGMA foreign_keys OFF\n2 connection leaks"| ProdDB[("InventoryDB.db (102 KB)\n15 tables, 4 triggers, 3 views\nCommitted in Git")]
    OrphanDB[("inventory.db (12 KB)\nOnly admin_users\nUnused artifact")] -.->|"Dead artifact in Git"| Monolith
    Schema["design.sql (211 LOC)"] -.->|"Never invoked by app.py"| ProdDB
```

### Baseline Metrics Summary
* **Size:** 1,184 LOC (914 SLOC, 634 LLOC, 7% comments) in a single Python module (`app.py`).
* **Maintainability Index (MI):** `25.28` (borderline low maintainability for monolithic file).
* **Cyclomatic Complexity (CC):** Average `2.825` across 40 blocks; **Hotspots:** `new_sale` (CC=12, Grade C), `inventory_report` (CC=10, Grade B), `new_purchase` (CC=9, Grade B), `sales_report` (CC=6), `inventory_transfer` (CC=6), `api_inventory_transfer` (CC=5).
* **Duplication:** ~65 lines of identical stock-transfer transaction logic copy-pasted between `api_inventory_transfer` (L923-989) and `inventory_transfer` (L992-1062).
* **Linting (`ruff`):** 209 extended rule violations (149 `W293`, 43 `E501`, 11 `W291`, 3 `F401`, 1 `S201`, 1 `S105`, 1 `W292`) and 2 `BLE001` blind exception catches.
* **Security (`bandit`):** 1 High (`B201` CWE-94 `app.run(debug=True)` RCE exposure), 1 Low (`B105` CWE-259 hardcoded `secret_key`), plus manual findings: hardcoded default admin password `admin123`, raw exception leakage `str(e)` in JSON 500, disabled SQLite foreign keys.
* **Defects Found:** Connection leaks in `edit_customer` (L231-242) and `edit_product` (L308-320); broken manual `BEGIN/COMMIT/ROLLBACK` on default sqlite3 isolation level; negative transfer quantity accepted; unvalidated `int()`/`float()` conversions; schema not auto-created on fresh DB; 8 orphan HTML templates; 1 unused DB binary (`inventory.db`).
* **Testing & DevOps:** 0 tests, **0.0% coverage**, no `requirements.txt`, no `.gitignore`, no Dockerfile, no CI/CD, single monolithic `Initial commit`.

---

## 3. Project Governance Plan

### SDLC Comparison & Selected Approach
| Criterion | Predictive (Waterfall) | Pure Agile (Scrum) | **Hybrid Iterative (Selected)** |
|---|---|---|---|
| **Requirements Stability** | Assumes frozen upfront specs | High tolerance for change | Fixed quality/compliance gates + iterative refactoring |
| **Legacy Risk Control** | Late integration testing (high risk) | Fast feedback via CI | Upfront discovery/baseline gate + short iterative sprints |
| **Governance & Auditability** | Strong formal artifacts | Lighter documentation | Formal Change Control & Risk Register + GitHub PR workflow |
| **Fit for Reengineering** | Poor (legacy unknowns emerge late) | Good, but needs formal rollback gates | **Optimal** — combines structured Phase-Gate baseline/rollback with iterative seam extraction & testing |

### Prioritized Backlog & Effort Estimation (PERT)
Formula: $E = \frac{O + 4M + P}{6}$, $\sigma = \frac{P - O}{6}$ (hours).

| ID | Work Item (MoSCoW) | Priority | SP | O (h) | M (h) | P (h) | PERT E (h) | Target Branch |
|---|---|---|---|---|---|---|---|---|
| **#1** | Baseline reverse engineering, static metrics & DB/template audit | Must | 3 | 1.5 | 2.5 | 4.0 | 2.6 | `docs/baseline-assessment` |
| **#2** | Governance plan, architecture recovery & strategy evaluation | Must | 3 | 2.0 | 3.0 | 4.5 | 3.1 | `docs/baseline-assessment` |
| **#3** | Introduce testability seams (`create_app`, DB config, `PRAGMA foreign_keys`, schema bootstrap) | Must | 5 | 2.5 | 4.0 | 6.5 | 4.2 | `feat/testability-seams` |
| **#4** | Extract domain services (`services/inventory_service.py`, `services/validation.py`) & fix defects/security | Must | 5 | 3.0 | 4.5 | 7.0 | 4.7 | `feat/testability-seams` |
| **#5** | Build automated regression test suite (unit, DB triggers, HTTP E2E, API, security) >= 85% cov | Must | 8 | 4.0 | 6.0 | 9.0 | 6.2 | `test/automated-regression-suite` |
| **#6** | DevOps modernization (`requirements.txt`, `pyproject.toml`, Docker, GitHub Actions CI gates) | Must | 3 | 1.5 | 2.5 | 4.0 | 2.6 | `ci/devops-and-docker` |
| **#7** | Post-change evaluation (Before/After metrics), validation & rollback runbook | Must | 2 | 1.0 | 2.0 | 3.0 | 2.0 | `docs/after-evaluation-and-rollback` |
| **#8** | Clean up unused artifacts (`inventory.db`, orphan templates) — deferred/flagged | Could | 1 | 0.5 | 1.0 | 1.5 | 1.0 | Deferred to Phase 2 |
| | **Total (Must-Have Scope, #1–#7)** | | **29** | **15.5** | **24.5** | **38.0** | **25.4 h** | **3-Week Plan (1 Sprint/wk)** |

### Schedule (3-Week Iterative Release Plan)
* **Week 1 (Discovery & Governance Gate):** Complete #1, #2; sign off quality baseline & modernization strategy with Sponsor.
* **Week 2 (Testability & Regression Harness):** Complete #3, #4, #5; achieve >= 85% coverage & 0 critical security findings.
* **Week 3 (CI/CD, Validation & Release):** Complete #6, #7; dry-run rollback procedure, deliver final audit report & stakeholder demo.

### Change Control Process
All changes follow **Issue → Feature Branch → Automated CI Gate (`ruff` + `bandit` + `pytest --cov-fail-under=85`) → Peer Review → Non-Fast-Forward PR Merge (`--no-ff`) → Semantic Tagging (`v2.0.0`)**. Schema changes require a mandatory pre-migration backup of `InventoryDB.db` and tested rollback script.

### Risk Register
| Risk ID | Risk Description | Prob (1–5) | Impact (1–5) | Score | Mitigation Strategy | Contingency / Rollback |
|---|---|---|---|---|---|---|
| **R1** | Refactoring breaks existing routes or Jinja2 template variables | 3 | 5 | 15 | Preserve exact URL paths, form field names, and template context keys; write characterization tests first | `git revert` merge commit / redeploy `v1.0.0-legacy-baseline` |
| **R2** | Enabling `PRAGMA foreign_keys = ON` exposes corrupt rows in legacy DB | 3 | 4 | 12 | Run `PRAGMA foreign_key_check` before enabling in production; validate against snapshot of `InventoryDB.db` | Toggle `ENABLE_FOREIGN_KEYS=0` env flag during cleanup |
| **R3** | SQLite trigger double-application or mismatch during sales/purchases | 2 | 5 | 10 | Write dedicated DB trigger regression tests verifying `Stock_Quantity` and `Total_Amount` invariants | Restore pre-release DB snapshot |
| **R4** | Removing `debug=True` / hardcoded secret breaks local developer startup | 2 | 3 | 6 | Provide safe dev defaults via env vars (`FLASK_DEBUG`, `SECRET_KEY`, `DATABASE_PATH`) documented in README | Supply `.env.example` template |
| **R5** | Scope creep into full UI/microservice rewrite misses deadline | 4 | 4 | 16 | Strict MoSCoW prioritization; defer DB engine migration & orphan template deletion to Phase 2 | Cut "Could-Have" items (#8) |
| **R6** | Flaky tests due to shared SQLite file or `date('now')` timezone drift | 3 | 3 | 9 | Use per-test `tmp_path` isolated SQLite DB via `pytest` fixtures | Pin test dates explicitly in fixtures |

---

## 4. Modernization Strategy & Target Architecture

### Comparison of Alternatives (Weighted Scoring: 1 = Poor, 5 = Excellent)
| Criterion (Weight) | Alt A: Status Quo (Manual QA) | Alt B: Black-Box E2E Only (Selenium) | **Alt C: Testability Seams + Layered Regression Suite + CI (Selected)** | Alt D: Full Rewrite (FastAPI + PostgreSQL) |
|---|---|---|---|---|
| Business Continuity / Low Risk (25%) | 3 (0.75) | 4 (1.00) | **5 (1.25)** | 1 (0.25) |
| Regression Defect Detection (25%) | 1 (0.25) | 3 (0.75) | **5 (1.25)** | 4 (1.00) |
| Maintainability & Tech Debt Reduction (20%) | 1 (0.20) | 1 (0.20) | **4 (0.80)** | 5 (1.00) |
| Delivery Speed / Effort Feasibility (15%) | 5 (0.75) | 3 (0.45) | **4 (0.60)** | 1 (0.15) |
| Security & DevOps Readiness (15%) | 1 (0.15) | 2 (0.30) | **5 (0.75)** | 5 (0.75) |
| **Weighted Total (Max 5.00)** | **2.10** | **2.70** | **4.65 (Winner)** | **2.85** |

**Rationale:** Following Michael Feathers' *Working Effectively with Legacy Code* methodology, **Alternative C** delivers the highest ROI and lowest operational risk. Instead of a high-risk big-bang rewrite (Alt D) or brittle UI-only tests (Alt B), we introduce minimal, backwards-compatible **testability seams** (App Factory, configurable DB path, context-managed connections, extracted pure validation & inventory transfer services) and establish an automated **test pyramid** (Unit -> DB/Trigger Integration -> Flask TestClient E2E -> Security Regression) enforced by CI/CD.

### To-Be Target Architecture
```mermaid
flowchart TB
    CI["GitHub Actions CI/CD\n(ruff + bandit + radon + pytest >=85% + Docker)"] -.->|"Quality Gates"| AppFactory
    Client["Web Browser / pytest Flask TestClient"] --> AppFactory["app.py — create_app(config)\nRoutes + Auth + Config Injection\nNo import-time side effects"]
    AppFactory --> Services["inventory_app/services.py\nDomain Logic & Input Validation\n(transfer_inventory, sale/purchase parsers, calculators)"]
    AppFactory --> DBModule["inventory_app/db.py\nContext-managed SQLite connections\nPRAGMA foreign_keys = ON\nSchema bootstrap from design.sql"]
    Services --> DBModule
    DBModule -->|"Prod: DATABASE_PATH\nTests: tmp_path/test.db"| SQLite[("SQLite DB\n(15 tables + 4 triggers + 3 views)")]
    Tests["tests/ Automated Regression Suite\nUnit | DB Triggers | Routes E2E | API | Security"] -->|"Isolated temp DB per test"| AppFactory
    Tests --> Services
```

### Modernization Roadmap
* **Phase 1 (Implemented Now — Release v2.0.0):** Testability seams, domain service extraction for high-risk duplicated/complex flows, defect & security remediation, >= 85% automated regression suite, Docker & GitHub Actions CI.
* **Phase 2 (Next Quarter — Release v2.1.0):** Split monolithic routes into Flask Blueprints (`auth`, `catalog`, `transactions`, `reports`), clean up 8 orphan templates & unused `inventory.db`, add CSRF protection (`Flask-WTF`), fix category placeholder design.
* **Phase 3 (Long-Term — Release v3.0.0):** Migrate persistence layer to SQLAlchemy + Alembic migrations (enabling PostgreSQL for multi-user concurrency) and add RBAC roles beyond single admin.
