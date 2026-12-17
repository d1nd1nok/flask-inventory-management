# Inventory Management System — Automated Regression Testing & Modernization

**Course:** SFT7303 — Software Development Management and Reengineering  
**Project Topic (#10):** Automated Regression Testing for Legacy Systems (Establish a Quality Baseline and Improve Testability and Coverage)  
**Upstream Legacy System:** [`waseemnabi08/flask-inventory-management`](https://github.com/waseemnabi08/flask-inventory-management) (baseline commit `79d184e`, tagged `v1.0.0-legacy-baseline`)

---

## Executive Summary of Reengineering Improvements

| Metric | Legacy Baseline (`v1.0.0-legacy-baseline`) | Modernized (`v2.0.0-modernized`) | Delta |
|---|---|---|---|
| **Automated Tests** | 0 | **78 passing** | +78 tests |
| **Combined Statement + Branch Coverage** | 0.0% | **97%** | +97 pp |
| **Code Structure** | 1,184-LOC God File (`app.py`) | Modular `create_app()` + 6 focused modules | Decoupled seams |
| **Max Cyclomatic Complexity** | 12 (Grade C, `new_sale`) | 10 (Grade B; all routes <= 7) | 0 Grade C/D/F |
| **Maintainability Index (`app.py` / Avg)** | 25.28 | 43.80 / **47.82 avg** | +89% avg |
| **Lint Violations (`ruff` extended)** | 209 (7 default) | **0** | -100% |
| **Security Findings (`bandit`)** | 2 (1 High RCE `B201`, 1 Low `B105`) | **0** | -100% |
| **Critical Production Bugs Discovered & Fixed** | Undetected | **5 fixed** (purchase JS mismatch, salary template crash, 2 DB connection leaks, negative transfer validation) | Verified by tests |
| **CI/CD & Containerization** | None | GitHub Actions (`ruff`, `bandit`, `radon`, `pytest >=85%`) + non-root `Dockerfile` | Automated gates |

---

## Project Structure

```text
.
├── app.py                                # Application Factory create_app() + Auth routes
├── inventory_app/
│   ├── __init__.py
│   ├── db.py                             # Context-managed SQLite seam, PRAGMA FK, schema bootstrap
│   ├── services.py                       # Pure validators, form parsers, atomic transfer, chart builders
│   ├── routes_catalog.py                 # Customers, products, suppliers, locations, employees, categories
│   ├── routes_transactions.py            # Sales, purchases, transfers, AJAX APIs
│   └── routes_reports.py                 # Dashboard, sales/inventory reports, /health endpoint
├── tests/
│   ├── conftest.py                       # Isolated tmp_path DB fixtures + legacy DB snapshot fixture
│   ├── test_services_unit.py             # Unit tests for validators, parsers, charts, transfers
│   ├── test_db_and_triggers.py           # Schema bootstrap, FK checks, SQLite triggers, legacy DB compat
│   ├── test_routes_catalog.py            # Auth & catalog CRUD characterization tests
│   ├── test_routes_transactions_and_reports.py  # Sales, purchases, transfers, API, reports, /health
│   └── test_security_regression.py       # AuthZ, SQLi safety, secret hygiene, no import side-effects
├── docs/
│   ├── architecture_and_governance.md    # As-Is/To-Be diagrams, SDLC, PERT, Risks, Strategy Matrix
│   ├── validation_and_rollback.md        # Measurable acceptance criteria, security checks & rollback runbook
│   └── evidence/
│       ├── baseline/                     # Raw tool logs captured on v1.0.0-legacy-baseline
│       └── after/                        # Raw tool logs captured on v2.0.0-modernized
├── .github/workflows/ci.yml              # Automated lint, SAST, coverage >=85%, and Docker build
├── Dockerfile                            # Non-root Python 3.12 Gunicorn container with HEALTHCHECK
├── pyproject.toml                        # Pytest, coverage, and ruff configuration
├── requirements.txt / requirements-dev.txt
└── design.sql                            # Canonical SQLite schema (14 tables, 4 triggers, 3 views)
```

---

## Quick Start & Reproducible Verification Commands

### 1. Setup Virtual Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

### 2. Run Automated Regression Suite & Quality Gates (Exact CI Commands)
```bash
# Run full test suite with branch coverage (enforces >= 85% gate)
pytest --cov-fail-under=85

# Run static linting & complexity checks
ruff check app.py inventory_app/ tests/

# Run static security analysis (SAST)
bandit -r app.py inventory_app/

# Inspect complexity & maintainability metrics
radon cc -s -a app.py inventory_app/
radon mi -s app.py inventory_app/
```

### 3. Run Application Locally
```bash
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export DATABASE_PATH="InventoryDB.db"
python app.py
# Open http://127.0.0.1:5000/  (Health probe: http://127.0.0.1:5000/health)
```

### 4. Run with Docker
```bash
docker build -t inventory-management:v2 .
docker run -p 5000:5000 -e SECRET_KEY="$(openssl rand -hex 32)" inventory-management:v2
```

---

## Attribution & Academic Integrity
* Original legacy application: `waseemnabi08/flask-inventory-management` (commit `79d184e`, preserved verbatim under tag `v1.0.0-legacy-baseline`).
* All modernization commits, extracted seams, regression tests, CI/CD workflows, and analytical reports were authored for SFT7303 and are traceable in Git history (`git log --graph --oneline --decorate`).
