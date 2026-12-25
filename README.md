# Pennywise — Expense Tracker & Financial Analytics (v4.1)

A portfolio-ready full-stack personal finance application for an entry-level Python developer. Built with Django REST Framework, React, Recharts, PostgreSQL (optional for local development), JWT authentication, and a responsive interface.

## Features

- Registration, login, refresh-token rotation and revocation, logout, password reset, profile dropdown, name and display currency settings, and password change with session revocation.
- Income and expense transactions: create, edit, delete, search, category/account/payment-method/amount/date filters, sorting, and server-side pagination. Searchable, editable account picker lets users select an existing account or type a new bank/wallet/source directly in the transaction form.
- Default and user-defined income/expense categories; bank, cash, wallet and credit-card ledgers with opening balances.
- Monthly overall and category budgets, utilization percentages and persistent 80% / 100% in-app alerts.
- Dashboard: net balance, income, expenses, savings rate, category spending, 6-month trends, recent transactions, and budgets.
- Analytics: custom date range, daily/weekly/monthly/yearly grouping, category breakdown, payment-method breakdown, average daily expense, previous-period comparison and rule-based insights.
- Reports: CSV, Excel and PDF downloads.
- Selected advanced features: **CSV bank statement import, PDF financial reports, editable custom accounts, high-contrast light/dark mode**.
- User-scoped access, validation, decimal money fields, database constraints, Django ORM aggregation, tested APIs, OpenAPI/Swagger, Docker Compose and a GitHub Actions workflow.

Not included: savings goals, inter-account transfers, recurring payments, paid bank APIs, automatic bank synchronization, currency conversion, AI/ML or Celery/Redis. Accounts are manually maintained ledgers, not linked bank accounts.

## Upgrading from an earlier version

1. Stop both development servers. Back up your existing `backend/db.sqlite3`, `backend/.env` and any old `backend/private_receipts/` directory (or back up PostgreSQL and the old receipt volume). Keep backups private.
2. Extract this ZIP and replace the source files without overwriting your database or existing environment settings. Prefer extracting into a clean source folder and copying back the database and .env. The ZIP contains no local database, credentials, or private attachments. If overlaying files, remove the two obsolete source files `backend/tracker/receipts.py` and `backend/tracker/account_recognition.py`, and old `tests/browser_smoke_v2.py` and `tests/browser_smoke_v3.py`.
3. Install the updated dependencies. A fresh virtual environment avoids retaining unnecessary packages. If you already use `.venv312`, use that Python path instead.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

4. In the frontend terminal, run `npm ci` and `npm run dev`. Sign in again if necessary.

**Important migration notice:** v4 removes image/PDF attachments and OCR entirely while retaining payee, transaction details and all account/category data. Migration 0003 permanently removes the old attachment metadata table. Old uploaded files are intentionally not deleted from disk; they will no longer be accessible in the application. Preserve a private backup of the old database and files before migrating. After verifying the upgrade, you can manually remove the obsolete storage if no longer needed. Historical migration 0001/0002 and their path helpers are retained solely for database migration compatibility. CSV uploads remain unchanged. Version 4.1 improves browser report downloads without requiring a new database migration.

For Docker users, stop the old stack with `docker compose down` **without -v**, replace the source, and run `docker compose up --build -d`. The backend runs migrations automatically. Keep the original compose project name and PostgreSQL volume. The obsolete receipt volume is no longer mounted; do not delete it until you have backed up any files you wish to keep.

## Quick start on Windows (no Docker required)

Install **Python 3.12+** (with Python added to PATH), **Node.js 22 LTS or later**, and optionally Git. Extract the ZIP and open the project folder in VS Code.

### Terminal 1 — backend (PowerShell)

From the project root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

These commands call the virtual environment's Python directly. You do not need to change PowerShell's script execution policy or activate the environment.

On macOS/Linux, use `python3 -m venv .venv` and `.venv/bin/python` instead; replace `Copy-Item` with `cp`.

### Terminal 2 — frontend

Open a second terminal at the project root:

```powershell
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173** in your browser. Keep both terminals running. The frontend dev proxy forwards `/api` to Django on port 8000.

### Demo account

- Email: `demo@pennywise.test`
- Password: `DemoPass!2026`

The seed command creates fictional transactions for the last six months relative to the system date, budgets and sample accounts. It is idempotent and never modifies an existing demo account. Use this credential only on a local development machine; never seed the public demo user into a real deployment with private data.

Create a new account to start with a blank ledger and default categories.

### PostgreSQL + Docker alternative

With Docker Desktop running, open the project root:

```bash
docker compose up --build -d
docker compose exec backend python manage.py seed_demo
```

Open http://localhost:5173. The API docs are at http://localhost:8000/api/docs/. The PostgreSQL port is not published to your computer, which avoids clashes with an installed database. The database is stored in a named Docker volume. Stop with `docker compose down`. Avoid `down -v` unless you explicitly want to erase stored records.

For a manual PostgreSQL setup, install PostgreSQL, create a database and database user, and uncomment/configure the `DB_*` variables in backend/.env. Apply migrations to the new database. SQLite is the beginner-friendly default.

## How to use

1. Register or sign in using the demo account.
2. Create accounts and categories as needed.
3. Add income and expenses from the Transactions page. Enter transaction details manually. Select a saved account or type a custom name directly in the Account / payment source field. Title, amount, category and account are required; payee/payer and description are optional.
4. Set an overall and/or category-specific budget for a month. Alerts are generated once per budget record per threshold (80%, 100%) when transactions or budgets are saved. Alerts retain historical crossing events.
5. On Analytics, choose your date range and grouping. On Reports, export CSV, XLSX or PDF.
6. Click the top-right profile avatar to open Profile or Logout. Change your password from Profile using your current password. Use the theme button to switch theme; choice persists on the device.

### Select or type an account / source

- The transaction's Account / payment source field is a searchable combobox. Focus the field or use the arrow to list saved bank accounts, cash accounts, wallets and credit cards.
- Enter a name such as `SBI Salary 1234`, `HDFC Personal`, `Cash` or `Office Wallet`. Select an exact saved account or choose **Use new account**; typing a new name and saving has the same result. Select its account type. The account is created atomically with the valid transaction (not on each keystroke), initially with a zero opening balance. Adjust the balance in Accounts later.
- Saved account names are reused case-insensitively, instead of creating duplicates. The new account appears in Accounts, transaction filters and subsequent account pickers.
- An account label is a manually maintained ledger, not a live connected bank account.

### CSV bank statement import
Bank exports vary. This application accepts a **normalized CSV**, not every raw bank statement format. Download a sample CSV from the Transactions import dialog or use samples/bank-statement.csv. Create the named account and category first; default categories and Cash are available on registration.

Accepted layouts:
```csv
date,title,type,amount,category,account,payment_method,description,reference
2026-01-01,Groceries,expense,450.50,Food,Cash,UPI,Weekly grocery shopping,REF-123
```
or
```csv
date,title,debit,credit,category,account,payment_method,description,reference
2026-01-01,Groceries,450.50,,Food,Cash,UPI,Weekly grocery shopping,REF-123
```
- UTF-8, comma-delimited; dates are YYYY-MM-DD (not future dates).
- Required category and account names are case-insensitive, but must belong to the current account. Type must be income/expense and match category.
- Payment method must be UPI, Cash, Debit Card, Credit Card, Bank Transfer, or Other.
- With debit/credit, exactly one must be positive; amounts must not include currency symbols or grouping separators.
- Maximum 2 MB and 2,000 rows per import. Invalid rows cancel the entire import, with row-level feedback.
- A fingerprint of imported fields (including optional reference) prevents duplicate CSV records. Provide unique bank references if otherwise identical transactions are legitimate. This does not deduplicate against manually entered transactions.
- The two included sample files contain overlapping example transactions; use one layout, or expect overlapping records with identical fingerprints to be skipped.

### Password reset
In local development the reset email is printed in the backend terminal. Copy the reset URL into the browser. For real email, configure SMTP in `.env`; a real mail provider is not configured.

## Architecture

```text
React + Vite + Recharts
          |
          | JSON REST API / JWT / multipart uploads
          v
Django REST Framework
  authentication -> permissions -> serializers -> viewsets
          |
          +-- Analytics service (Django ORM Sum, Q, TruncMonth, etc.)
          +-- CSV import (atomic transaction and fingerprints)
          +-- CSV/XLSX/PDF export
          |
          v
SQLite (local) / PostgreSQL (Docker or configured DB)
```

### Data model

User 1—1 Profile; User 1—N Account, Category, Transaction, Budget, BudgetAlert. Transaction payee/payer is optional. Each Transaction has one Account and one matching Category; each Budget has one optional expense Category (null means overall limit). BudgetAlert references a Budget and a threshold. Deletion of categories/accounts used in financial records is prevented. All transaction amounts are positive decimals; type determines direction.

### API reference

Swagger UI: http://localhost:8000/api/docs/ ; raw OpenAPI schema: http://localhost:8000/api/schema/.

| Method | Path | Purpose |
|---|---|---|
| POST | /api/auth/register/ | email, name, password |
| POST | /api/auth/login/ | username (email), password |
| POST | /api/auth/refresh/ | refresh token |
| POST | /api/auth/logout/ | revoke refresh token |
| POST | /api/auth/password-reset/ | email |
| POST | /api/auth/password-reset/confirm/ | uid, token, password |
| GET/PATCH | /api/profile/ | profile and currency |
| POST | /api/profile/change-password/ | current_password, new_password, confirm_password |
| GET/POST | /api/transactions/ | list/create |
| GET/PATCH/DELETE | /api/transactions/{id}/ | transaction detail |
| GET/POST/PATCH/DELETE | /api/categories/[id]/ | category management |
| GET/POST/PATCH/DELETE | /api/accounts/[id]/ | account management |
| GET/POST/PATCH/DELETE | /api/budgets/[id]/ | budget management |
| GET | /api/notifications/ | budget alerts |
| POST | /api/notifications/{id}/mark_read/ | read alert |
| POST | /api/notifications/read_all/ | read all |
| GET | /api/analytics/?start=YYYY-MM-DD&end=YYYY-MM-DD&group=month | analytics |
| POST | /api/import/ | multipart field: file |
| GET | /api/reports/?start=YYYY-MM-DD&end=YYYY-MM-DD&file_type=pdf | csv / xlsx / pdf |

Pass `Authorization: Bearer <access>` for protected requests. On transaction creation or update, send either the existing `account` ID or `new_account_name` with optional `new_account_type` (Bank, Cash, Wallet, Credit Card). New names are created or an existing case-insensitive match is reused during valid transaction save. Transaction create/update accepts JSON (not multipart uploads). Transaction filters: search, type, category, account, payment_method, start, end, min_amount, max_amount, ordering and page.

### Calculations and limitations
- Net balance = income − expenses within selected dates; account balance = opening balance + all recorded income − all recorded expenses. Credit cards are represented as manual net ledgers, not credit-limit products.
- Savings rate = net income / income × 100, undefined when there is no income.
- Display currency only relabels recorded amounts, not FX conversion. Use one currency consistently.
- Spending comparison is the preceding equal-duration period; month-to-date uses the previous month through the matching day (bounded by month end).
- Average daily expense divides spending by all days in the range, including those without transactions.
- Reports are capped at 10,000 transactions per export.
- If PDF generation fails with an import error for PIL._imaging, reinstall Pillow using the same virtual environment used to run Django: `python -m pip uninstall -y Pillow`, then `python -m pip install --no-cache-dir --only-binary=:all: Pillow`. Restart Django.
- Report downloads validate the binary response and use a safe browser fallback when object URLs fail. A successful request is not treated as a completed download until the browser has been asked to save a valid file.
- PDF uses built-in PDF fonts; basic Latin text and currency codes are supported. Non-Latin report text may require a registered Unicode font.

## Run tests

```bash
# From backend/ with dependencies installed:
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test

# From frontend/:
npm ci
npm run build
```

Twelve backend integration tests cover login/registration/refresh/logout, password reset/change, user isolation, manual transaction validation and search, analytics, account balances, budget notifications, CSV import rollback/deduplication, CSV/XLSX/PDF export, custom account creation/reuse, and rejection of removed attachment endpoints and upload payloads.
The GitHub Actions workflow runs backend tests and builds the frontend on pushes and pull requests.

## Production considerations

This project is for local development and portfolio review. It has not been security-audited. Before a public deployment use HTTPS, production WSGI/ASGI process manager and reverse proxy/static hosting, DEBUG=false, a fresh strong SECRET_KEY, restrictive ALLOWED_HOSTS and CORS, managed PostgreSQL, secure backups, SMTP, CSV upload limits, and appropriate security monitoring. JWT refresh tokens currently live in sessionStorage for a local SPA; a hardened implementation should use secure HttpOnly cookie-based refresh-token storage and an appropriate CSRF strategy. Access tokens remain valid until expiry after ordinary logout; password change or reset invalidates the old access tokens and revokes all refresh tokens. The included Docker Compose uses development servers and intentionally local-only port bindings. No public deployment or real bank integration is provided.

### Optional browser smoke test
With the local demo backend and frontend running, install Playwright into a test Python environment:
```bash
pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py
```
This optional test signs in to the demo account, checks the dashboard, creates a uniquely named sample transaction, switches to dark theme, opens analytics, downloads a PDF and navigates on a mobile viewport. It leaves a fictional test transaction in the demo database; delete it from Transactions if desired.

Also run `python tests/browser_smoke_profile.py` for profile, password change, logout and dark chart tooltips; run `python tests/browser_smoke_accounts.py` for manual transaction entry, absence of image upload, custom account creation, and saved account selection. These tests create fictional local test users. Run `python tests/browser_smoke_reports.py` to verify PDF, CSV and XLSX downloads, the browser fallback, rejection of invalid file responses and recovery.
