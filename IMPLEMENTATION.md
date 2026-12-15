# Project Implementation Document — Expense Tracker & Budget Advisor

## 1. Project Overview

- **Expense Tracker & Budget Advisor** is a full-stack financial analytics web application designed with a dark navy-indigo glassmorphic UI and neon-purple accents. It enables users to track income and expenses in **INR (`₹`)**, monitor monthly budgets, visualize category spending through a **dynamic Sankey budget flow**, manage **bill reminders** (EB Bill, Phone Recharge, Rent, Wi-Fi), track **savings & investments** (Monthly Savings, Mutual Funds SIP, Emergency Fund, FD/RD, Gold), upload CSV/Excel transaction sheets, generate **CSV/PDF reports**, and ask financial questions to a **Python + Pandas AI Budget Advisor** powered by real database records.

---

## 2. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend Markup & Styling** | HTML5, CSS3 (Custom Glassmorphic Dark Theme) | Responsive SPA layout, sidebar navigation, modals, tables, and cards |
| **Frontend Logic** | Vanilla JavaScript (`ES6+`) | API integration, state management, DOM rendering, event handling |
| **Sankey Visualization** | D3.js (`v7.9.0`) | Dynamic filled-ribbon Sankey budget flow with Total Budget source & central asterisk hub |
| **Charts & Analytics** | Chart.js (`v4.4.3`) & Custom SVG | Spending Trend line/area chart, Weekly Statistics grouped bar chart, Category donut rings |
| **Backend Framework** | Python `3.11+`, Flask (`3.1.1`), Flask-CORS | REST API endpoints, template serving, file upload & report download |
| **ORM & Database** | Flask-SQLAlchemy (`3.1.1`), PyMySQL (`1.2.0`), MySQL `8.0+` | Persistent relational storage (with `DB_ENGINE=sqlite` dev/test option) |
| **Data Processing & AI** | Pandas (`2.3.1`), NumPy (`2.3.1`) | Aggregations, MoM comparisons, goal-gap calculations, CSV/Excel validation |
| **PDF & Excel Support** | ReportLab (`5.0.0`), OpenPyXL (`3.1.5`) | Formatted PDF financial reports & `.xlsx` spreadsheet parsing |
| **Testing** | Pytest (`9.1.1`) | Automated API, analytics, upload, bill reminder, and report verification |

---

## 3. Full Project File Structure

```text
ExpenseTracker/
├── app.py                      # Flask application factory, REST APIs, and UI routes
├── config.py                   # Environment-based DB URI builder (MySQL / SQLite dev)
├── models.py                   # SQLAlchemy ORM models (User, Category, Expense, Income, Budget, BillReminder)
├── seed.py                     # Initial demo dataset seeder (Indian Rupees / Dec 2026)
├── schema.sql                  # MySQL DDL script for database and all 6 tables
├── requirements.txt            # Python package dependencies
├── .env.example                # Environment variable template for MySQL & Flask secrets
├── sample_expenses.csv         # Sample CSV dataset for testing bulk uploads
├── README.md                   # Quickstart instructions
├── IMPLEMENTATION.md           # Full project implementation documentation (this file)
├── services/
│   ├── analytics.py            # Pandas dashboard summary, Sankey, trend, category, statistics & calendar
│   ├── ai_advisor.py           # Real-data AI Insights card & goal/bill/category Q&A engine
│   ├── predictive_service.py   # Predictive next-month recurring expense & date forecaster
│   ├── upload_service.py       # CSV/Excel parser, row validator, and bulk DB importer
│   └── report_service.py       # Monthly report builder + CSV and ReportLab PDF exporters
├── templates/
│   └── index.html              # Main SPA shell (Dashboard + 7 sidebar pages + modals)
├── static/
│   ├── css/
│   │   └── styles.css          # Dark navy/indigo & neon-purple glassmorphic responsive styles
│   └── js/
│       ├── api.js              # Fetch wrapper for all Flask REST API endpoints
│       ├── sankey.js           # D3.js dynamic filled-ribbon Sankey budget flow renderer
│       ├── charts.js           # Chart.js Spending Trend, Statistics bars, and Category donut rings
│       ├── calendar.js         # Interactive monthly calendar with activity dots & date drawer
│       └── app.js              # Page navigation, state refresh, forms, upload, advisor, and bills
└── tests/
    └── test_app.py             # Pytest suite covering all core modules and endpoints
```

---

## 4. System Architecture

```mermaid
flowchart LR
    subgraph Frontend ["Frontend (HTML5 / CSS3 / JS)"]
        UI["Dashboard & 7 Sidebar Pages"]
        D3["D3.js Sankey Flow"]
        CJS["Chart.js & Calendar"]
        APIJS["static/js/api.js"]
        UI --> D3
        UI --> CJS
        UI --> APIJS
    end

    subgraph Backend ["Backend (Python Flask)"]
        APP["app.py (REST APIs)"]
        AN["services/analytics.py (Pandas)"]
        AI["services/ai_advisor.py (Pandas)"]
        UP["services/upload_service.py"]
        REP["services/report_service.py (ReportLab)"]
        ORM["models.py (SQLAlchemy)"]
        APP --> AN
        APP --> AI
        APP --> UP
        APP --> REP
        AN --> ORM
        AI --> ORM
        UP --> ORM
        REP --> ORM
    end

    subgraph Database ["Database"]
        MYSQL[("MySQL Server\n(expense_tracker)")]
    end

    APIJS <-->|"JSON / Multipart / Blob"| APP
    ORM <-->|"PyMySQL"| MYSQL
```

---

## 5. Core Modules & Implementation Details

### 5.1 Dashboard & Top Summary Cards
- **Total Balance**, **Income**, **Expenses**, and **Limit** cards are calculated dynamically from `expenses`, `income`, and `users.monthly_limit` via `services/analytics.py`.
- Month-over-month percentage deltas compare the selected month against the previous month.
- Changing the top-right month picker (`#globalMonthPicker`) refreshes all dashboard widgets simultaneously.

### 5.2 Dynamic Sankey Budget Flow (Critical Feature)
- Implemented in `static/js/sankey.js` using D3.js SVG and fed by `GET /api/dashboard/sankey`.
- **Visual Design**:
  - Left **Total Budget** gradient block connected via a glowing purple bridge into the central square **8-pointed asterisk hub**.
  - Contiguous, proportional **filled SVG Sankey ribbons** flowing from the right edge of the hub to color-coded category bars and `₹` totals on the right.
  - Adding, editing, deleting, or uploading expenses updates ribbon thickness in real time.
  - Creating a new category automatically generates a new colored branch.
  - Exceeding the total budget triggers a clear **Overspending Alert** banner displaying the exact exceeded `₹` amount.

### 5.3 AI Insights & AI Budget Advisor
- **Dashboard AI Insights Card** (`GET /api/ai/insights`): Computes real budget utilization %, remaining `₹` amount, and actionable spending status.
- **AI Budget Advisor Page** (`POST /api/ai/ask`): Uses Python + Pandas in `services/ai_advisor.py` to answer:
  - **Savings Goal / Target Amount Queries** (e.g., *"I need 15000 for next month, what can I do?"*): Extracts the target `₹` amount, subtracts current expenses and **pending Bill Reminders** from monthly income, computes any shortfall, and recommends exact per-category `₹` reductions.
  - **Pending Bills Queries**: Lists unpaid bills (`EB Bill`, `Phone Recharge`, `Rent`, etc.) and due dates.
  - **Highest Spending Category**, **Month-over-Month Spikes**, **Expense Reduction Tips**, **Budget Exceedance**, and **Monthly Financial Summary**.

### 5.4 Upload Expenses (CSV / Excel) & Manual Entry
- `services/upload_service.py` accepts `.csv`, `.xlsx`, and `.xls` files via `POST /api/upload/preview`.
- Normalizes column aliases (`date`, `title`, `category`, `amount`, `notes`), validates dates and positive amounts, separates valid vs. invalid rows with row-level error messages, and imports valid records via `POST /api/upload/confirm` (auto-creating any new categories).

### 5.5 Transactions, Category Analysis & Budget Planner
- **Transactions**: Combined expense + income ledger with search, type filter, category filter, date filter, inline edit modal, and delete.
- **Category Analysis**: Category-wise `₹` breakdown, share %, previous month comparison, MoM % change, and custom category creation with color picker.
- **Budget Planner**: Set/update total monthly budget and category-specific budgets with utilization bars and overspending warnings.

### 5.6 Bill Reminder & Predictive Next-Month Expense Alerts
- Dedicated sidebar section (`#page-bills`) backed by the `bill_reminders` table and `services/predictive_service.py`.
- Includes quick presets for **EB Bill**, **Phone Recharge**, **House Rent**, and **Wi-Fi**, urgency badges (`Overdue`, `Due Soon`, `Upcoming`, `Paid`), and a **Mark Paid** action that logs the bill as an expense in the tracker.
- **Predictive Next-Month Expense Alerts** (`GET /api/predictive-alerts`): Forecasts next month's mandatory/recurring expenses (House Rent, EB Bill, Mobile Recharge, Gas, Internet) with expected dates, predicted `₹` amounts, confidence scores, and budget-share alerts using both recurring bills and Pandas historical pattern detection.

### 5.7 Calendar & Reports
- **Calendar** (`static/js/calendar.js`): Monthly grid with prev/next month navigation, activity indicator dots, and clickable date drawer showing that day's transactions.
- **Reports** (`services/report_service.py`): Monthly summary cards, transaction table, and one-click **CSV** and **PDF** downloads.

---

## 6. MySQL Database Design

### 6.1 Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ CATEGORIES : owns
    USERS ||--o{ EXPENSES : records
    USERS ||--o{ INCOME : receives
    USERS ||--o{ BUDGETS : sets
    USERS ||--o{ BILL_REMINDERS : tracks
    CATEGORIES ||--o{ EXPENSES : classifies
    CATEGORIES ||--o{ BUDGETS : scopes

    USERS {
        int id PK
        varchar name
        varchar email UK
        varchar password_hash
        decimal monthly_limit
        timestamp created_at
    }
    CATEGORIES {
        int id PK
        int user_id FK
        varchar name
        varchar color
        varchar icon
    }
    EXPENSES {
        int id PK
        int user_id FK
        int category_id FK
        varchar title
        decimal amount
        date expense_date
        text notes
    }
    INCOME {
        int id PK
        int user_id FK
        varchar source
        decimal amount
        date income_date
        text notes
    }
    BUDGETS {
        int id PK
        int user_id FK
        int category_id FK "NULL for Total Budget"
        varchar month "YYYY-MM"
        decimal amount
    }
    BILL_REMINDERS {
        int id PK
        int user_id FK
        varchar title
        varchar bill_type
        decimal amount
        date due_date
        varchar frequency
        varchar status "pending | paid"
    }
```

### 6.2 Table Summary
1. **`users`**: Stores user profile (`name`, `email`, `password_hash`, `monthly_limit`) and timestamps.
2. **`categories`**: Stores user-defined expense categories (`name`, `color`, `icon`) with unique `(user_id, name)` constraint.
3. **`expenses`**: Stores expense records linked to `users(id)` and `categories(id)` with index on `(user_id, expense_date)`.
4. **`income`**: Stores income entries (`source`, `amount`, `income_date`) linked to `users(id)`.
5. **`budgets`**: Stores monthly total budgets (`category_id IS NULL`) and category budgets for `YYYY-MM`.
6. **`bill_reminders`**: Stores recurring/one-time bills (`EB Bill`, `Phone Recharge`, `Rent`, etc.) with `due_date`, `frequency`, `status`, and `paid_at`.

---

## 7. REST API Endpoints

| Module | Method | Endpoint | Description |
|---|---|---|---|
| **Health & UI** | `GET` | `/` | Serve main SPA dashboard |
| | `GET` | `/api/health` | Backend & database health check |
| **Users** | `GET`, `PUT` | `/api/users/current` | Get or update active user profile & monthly limit |
| | `GET`, `POST` | `/api/users` | List or register users |
| **Categories** | `GET`, `POST` | `/api/categories` | List or create expense categories |
| | `PUT`, `DELETE` | `/api/categories/<id>` | Update or delete a category |
| **Expenses** | `GET`, `POST` | `/api/expenses` | List (filtered) or create an expense |
| | `PUT`, `DELETE` | `/api/expenses/<id>` | Update or delete an expense |
| **Income** | `GET`, `POST` | `/api/income` | List or create income entries |
| | `PUT`, `DELETE` | `/api/income/<id>` | Update or delete an income entry |
| **Transactions** | `GET` | `/api/transactions` | Unified, searchable, filterable expenses + income |
| **Budgets** | `GET`, `POST` | `/api/budgets` | Get monthly budgets with utilization or upsert budget |
| | `PUT`, `DELETE` | `/api/budgets/<id>` | Update or delete a budget |
| **Bill Reminders** | `GET`, `POST` | `/api/bills` | List bill reminders with urgency or create a bill |
| | `POST` | `/api/bills/<id>/pay` | Mark bill paid and log as an expense |
| | `PUT`, `DELETE` | `/api/bills/<id>` | Update or delete a bill reminder |
| **Predictive Alerts** | `GET` | `/api/predictive-alerts` | Predict next month's recurring expenses, dates & budget impact |
| **Savings** | `GET`, `POST` | `/api/savings` | List savings portfolio & totals or add a savings entry |
| | `PUT`, `DELETE` | `/api/savings/<id>` | Update or delete a savings entry |
| **Dashboard & Sankey** | `GET` | `/api/dashboard/summary` | Summary cards & monthly budget overview |
| | `GET` | `/api/dashboard/sankey` | Dynamic Sankey source, branches & overspend alert |
| | `GET` | `/api/dashboard/trend` | Spending trend (`week`, `month`, `year`) |
| | `GET` | `/api/dashboard/categories` | Category percentages & MoM comparison |
| | `GET` | `/api/dashboard/statistics` | Weekly Mon–Sun expenses vs. income |
| | `GET` | `/api/dashboard/calendar` | Daily activity totals for calendar dots |
| **File Upload** | `POST` | `/api/upload/preview` | Parse & validate CSV/Excel rows |
| | `POST` | `/api/upload/confirm` | Import validated rows into database |
| **AI Advisor** | `GET` | `/api/ai/insights` | Dashboard AI Insights panel summary |
| | `POST` | `/api/ai/ask` | Answer financial, goal-gap & bill questions |
| **Reports** | `GET` | `/api/reports` | Monthly financial report JSON |
| | `GET` | `/api/reports/export/csv` | Download monthly report as CSV |
| | `GET` | `/api/reports/export/pdf` | Download monthly report as PDF |

---

## 8. Step-by-Step Setup & Execution Guide

### Step 1: Install Python Dependencies
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Step 2: Configure MySQL Database
1. Start MySQL Server on port `3306`.
2. Execute `schema.sql` in MySQL Workbench or MySQL CLI:
   ```sql
   SOURCE schema.sql;
   ```
3. Copy `.env.example` to `.env` and set your credentials:
   ```env
   DB_ENGINE=mysql
   DB_HOST=localhost
   DB_PORT=3306
   DB_NAME=expense_tracker
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   SECRET_KEY=your-secret-key
   ```

### Step 3: Run the Application
```powershell
python app.py
```
Open **http://127.0.0.1:5000** in your browser.
*(For quick local testing without MySQL, run `$env:DB_ENGINE='sqlite'; python app.py`.)*

---

## 9. Testing Strategy & Verified Test Suite

Automated tests in `tests/test_app.py` verify:
1. **Health & UI Serving**: `GET /api/health` and `GET /`.
2. **Dashboard & Sankey Flow**: Summary totals, monthly budget, and category branches.
3. **Expense & Income CRUD**: Adding/deleting expenses and income updates balance, expenses, and overspending alerts.
4. **CSV Upload**: Valid/invalid row detection, auto-creation of new categories, and Sankey branch updates.
5. **Budget Updates & AI Advisor**: Budget changes, category queries, and savings goal-gap reduction plans.
6. **Bill Reminders**: Creating bills (`EB Bill`), marking paid (auto-logging expense), and deletion.
7. **Calendar & Reports**: Calendar activity dots, CSV export, and valid PDF export.

Run the full test suite with:
```powershell
pytest -v
```
