# Pennywise

**Expense Tracker & Financial Analytics**

**Live Demo:** [Open Pennywise](https://pennywise-expense-tracker-sable.vercel.app/)

A full-stack personal finance application for recording income and expenses, managing multiple payment accounts, tracking budgets, and understanding spending through interactive analytics.

Built with **Python, Django REST Framework, React, and PostgreSQL**.

## Features

| Feature | Description |
| --- | --- |
| **Transactions** | Add, edit, delete, search, filter, and categorize income and expenses. |
| **Financial dashboard** | View income, expenses, net balance, savings rate, and spending trends. |
| **Multiple accounts** | Manage bank, cash, wallet, and credit card accounts. Create a custom account directly from a transaction. |
| **Budgets** | Set monthly spending limits and receive in-app alerts at 80% and 100% utilization. |
| **Analytics** | Explore category and payment-method breakdowns, date ranges, and period comparisons. |
| **CSV import** | Import normalized bank statements with validation and duplicate detection. |
| **Reports** | Download financial records in PDF, CSV, and Excel formats. |
| **Authentication** | JWT login and refresh, registration, profile management, and password change/reset. |
| **Responsive interface** | Use light or dark mode on desktops and mobile devices. |

## Tech Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, Vite, Recharts |
| Backend | Python, Django, Django REST Framework |
| Database | SQLite (local development), PostgreSQL |
| Authentication | JWT with Simple JWT |
| Reports | ReportLab, openpyxl |
| Development & testing | Docker Compose, GitHub Actions, Django tests, Playwright |

## Getting Started

### Prerequisites

- Python 3.12
- Node.js 22 LTS or newer compatible version
- Git (to clone the repository)

The commands below start from the repository root.

### 1. Backend

Open a terminal in the project folder.

**Windows (PowerShell)**

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

**macOS / Linux**

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

### 2. Frontend

Open a second terminal from the repository root.

```bash
cd frontend
npm ci
npm run dev
```

| Service | Local URL |
| --- | --- |
| Application | [http://localhost:5173](http://localhost:5173) |
| API documentation | [http://localhost:8000/api/docs/](http://localhost:8000/api/docs/) |

Register a new account to start tracking transactions. To preview a populated dashboard locally, run `manage.py seed_demo` using the backend virtual environment, then sign in as `demo@pennywise.test` with `DemoPass!2026`. The seeded records and credentials are for local demonstration only.

### Optional: Docker

To run the frontend, backend, and PostgreSQL together, install Docker and run from the repository root:

```bash
docker compose up --build -d
```

Stop the stack with `docker compose down`. The named database volume retains records.

## Project Structure

```text
expense-tracker/
├── backend/          # Django project, REST APIs, models, and tests
├── frontend/         # React application, components, and charts
├── samples/          # Example bank statement CSV files
├── tests/            # Browser smoke tests
├── .github/          # CI workflow
├── compose.yaml      # Local Docker services
└── openapi.yaml      # API specification
```

## API & Data

The React frontend communicates with Django REST Framework through a JWT-authenticated REST API. Each user's financial records are scoped to that user.

| Endpoint | Purpose |
| --- | --- |
| `/api/auth/` | Registration, login, token refresh, and password management |
| `/api/transactions/` | Transaction management |
| `/api/accounts/` | Account management and balances |
| `/api/categories/` | Income and expense categories |
| `/api/budgets/` | Monthly budgets |
| `/api/notifications/` | Budget alerts |
| `/api/analytics/` | Financial summaries and trends |
| `/api/import/` | CSV import |
| `/api/reports/` | PDF, CSV, and Excel export |

Full endpoint definitions are available in the [OpenAPI specification](openapi.yaml).

**Try CSV import:** [Standard sample](samples/bank-statement.csv) · [Debit/credit sample](samples/debit-credit-statement.csv). Import requires existing account and category names. Identical imported records are skipped; imports are limited to 2,000 rows and 2 MB.

## Testing

Run Django checks and automated tests from `backend/`:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```

On macOS/Linux, use `.venv/bin/python` instead.

Run the frontend production build from `frontend/`:

```bash
npm run build
```

The project includes 12 backend integration tests, Playwright browser smoke tests, and a GitHub Actions workflow for automated checks.

## Deployment & Privacy

Pennywise is a portfolio application with manually maintained financial records; it does not connect to live bank accounts or perform currency conversion. The included Docker Compose configuration is for local development.

Before public deployment, configure HTTPS, production Django settings, PostgreSQL, email delivery, restricted CORS origins, backups, and environment secrets. Use fictional financial data for demos and never commit `.env`, database files, or personal transaction records.
