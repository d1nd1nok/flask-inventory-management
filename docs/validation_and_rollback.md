# Validation Criteria, Security Verification & Rollback Plan

**Release Target:** `v2.0.0-modernized` (upgrading from `v1.0.0-legacy-baseline`)  
**System:** Inventory Management System (Flask + SQLite)

---

## 1. Measurable Before / After Evaluation

| Quality Dimension | Metric | Baseline (`v1.0.0-legacy-baseline`) | Modernized (`v2.0.0-modernized`) | Acceptance Target | Status |
|---|---|---|---|---|---|
| **Test Automation** | Automated Test Count | 0 | **78 passing (4.10s)** | >= 40 | PASS |
| **Coverage** | Statement + Branch Coverage | 0.0% | **97.24%** (Stmts: 98.5%, Branches: 90.2%) | >= 85.0% | PASS |
| **Modularity** | Largest Python File (LOC) | 1,184 (`app.py`) | **443** (`routes_catalog.py`); `app.py` = 121 | <= 500 | PASS |
| **Maintainability** | Maintainability Index (MI) | 25.28 (`app.py`) | **43.80** (`app.py`), **47.82** module avg | >= 35.0 | PASS |
| **Complexity** | Max Cyclomatic Complexity | 12 (Grade C, `new_sale`) | **10** (Grade B); max route CC = **7** | <= 10 (no Grade C+) | PASS |
| **Duplication** | Transfer Logic Duplication | ~65 duplicated LOC | **0 LOC** (single `transfer_inventory`) | 0 | PASS |
| **Code Hygiene** | `ruff` Extended Violations | 209 (7 default) | **0** | 0 | PASS |
| **SAST Security** | `bandit` Issues (High / Low) | 2 (1 High `B201`, 1 Low `B105`) | **0** | 0 | PASS |
| **Legacy Compatibility** | Original `InventoryDB.db` Snapshot | Unverified | **9/9 core pages HTTP 200** | 100% pass | PASS |
| **Runtime Probes** | Operational Health Endpoint | Missing | `GET /health` -> 200 (`{"status":"ok"}`) | Implemented | PASS |

### Real Production Defects Discovered & Fixed Through Regression Testing
1. **Silent Purchase Item Loss (`templates/purchases/new.html` vs `app.py`):** Legacy UI posted indexed keys (`product_id[0]`), while legacy `new_purchase()` read `product_id[]`. Fixed via unified `_extract_form_rows()` and locked with regression test `test_new_purchase_with_indexed_js_keys_and_new_supplier`.
2. **Salary Page Crash (`/employees/salary`):** Legacy `employee_salary()` omitted `datetime` context required by `templates/employees/salary.html:35`, causing HTTP 500 (`UndefinedError`). Discovered by automated E2E suite, fixed, and verified.
3. **Database Connection Leaks (`edit_customer`, `edit_product`):** POST branches returned redirects before `conn.close()`. Eliminated globally via `db_session()` context manager.
4. **Unvalidated / Negative Stock Transfers & Broken Manual Transactions:** Legacy routes allowed negative quantities, same-location transfers, and threw `OperationalError` on manual `ROLLBACK`. Replaced with atomic `transfer_inventory()` service.
5. **Security Exposures:** Removed `debug=True` RCE exposure (`B201`), hardcoded `'your_secret_key'` (`B105`), hardcoded `'admin123'` credential, and raw SQLite exception leakage in API 500 responses.

---

## 2. Pre-Release Validation Checklist

1. **Automated CI Gate:** All steps in `.github/workflows/ci.yml` pass (`ruff`, `bandit`, `radon`, `pytest --cov-fail-under=85`, Docker build).
2. **Legacy Database Integrity Pre-Check:**
   ```bash
   sqlite3 InventoryDB.db "PRAGMA integrity_check; PRAGMA foreign_key_check;"
   ```
3. **Environment Configuration Verification:**
   * `SECRET_KEY` set to >= 32-byte cryptographically random value (not default).
   * `FLASK_DEBUG=0` enforced.
   * `DATABASE_PATH` points to persistent volume outside ephemeral container layer.
4. **Post-Deploy Smoke Verification (within 5 minutes of cutover):**
   * `curl -f http://127.0.0.1:5000/health` returns HTTP 200 `{"status": "ok"}`.
   * Admin login succeeds and `/dashboard`, `/products`, `/sales`, `/purchases`, `/employees/salary` return HTTP 200.

---

## 3. Recovery & Rollback Plan (Runbook)

### Rollback Triggers
Initiate immediate rollback if any of the following occurs within 30 minutes of deployment:
* `/health` returns HTTP 503 for > 60 seconds.
* Any core workflow (login, sale, purchase, inventory transfer) produces HTTP 500 errors.
* `PRAGMA foreign_key_check` or legacy DB data triggers unexpected `IntegrityError` blocking operations.

### Tier-1 Fast Mitigation (No Downtime — Foreign Key Compatibility Flag)
If legacy data contains orphan foreign keys that block transactions after enabling `PRAGMA foreign_keys = ON`:
```bash
export ENABLE_FOREIGN_KEYS=0
# Restart gunicorn/container to keep v2.0.0 running while cleaning corrupt rows offline
```

### Tier-2 Full Application & Database Rollback (RTO < 5 minutes, RPO = 0)
**Step 0 (Mandatory Pre-Release Backup before deployment):**
```bash
cp -p InventoryDB.db "InventoryDB.db.pre-v2.$(date +%Y%m%d%H%M%S).bak"
```

**Step 1 — Stop `v2.0.0-modernized` service / container:**
```bash
docker stop inventory-v2 || pkill -f gunicorn
```

**Step 2 — Restore exact baseline release from immutable Git tag:**
```bash
git fetch --tags
git checkout v1.0.0-legacy-baseline
```

**Step 3 — Restore pre-cutover SQLite snapshot (if any schema/data mutation occurred):**
```bash
cp -p InventoryDB.db.pre-v2.<TIMESTAMP>.bak InventoryDB.db
sqlite3 InventoryDB.db "PRAGMA integrity_check;"
```

**Step 4 — Restart baseline service and verify:**
```bash
python app.py   # or redeploy previous container tag inventory-management:v1.0.0
```
Record incident root cause and add a reproduction test case before re-attempting rollout.

---

## 4. Known Limitations & Phase 2 Recommendations

1. **CSRF Protection:** Legacy Jinja2 forms do not include CSRF hidden tokens; adding `Flask-WTF` CSRF protection requires updating all 15 POST templates (scheduled for Phase 2).
2. **SQLite Single-Writer Concurrency:** SQLite suits SMB single-node deployments but limits concurrent write throughput; migrating to PostgreSQL via SQLAlchemy + Alembic is planned for Phase 3.
3. **Legacy Artifacts Preserved for Compatibility:** Unused `inventory.db` (12 KB) and 8 orphan root HTML templates remain documented rather than deleted to keep Phase 1 strictly non-destructive.
4. **Category Placeholder Design:** `add_category()` still inserts a zero-price placeholder row in `Product` to preserve legacy schema compatibility; normalizing into a dedicated `Category` table is deferred to Phase 2.
