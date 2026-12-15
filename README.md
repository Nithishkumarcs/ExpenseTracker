# Expense Tracker & Budget Advisor

A full-stack financial analytics web application built with **HTML5, CSS3, JavaScript, Chart.js, D3.js, Python Flask, Pandas, ReportLab, and MySQL**.

## Features

- **Exact Dark Neon-Purple Dashboard**: Summary cards (Total Balance, Income, Expenses, Limit), dynamic Sankey budget flow, AI Insights panel, interactive Calendar, Recent Transactions, Spending Trend line chart, Monthly Budget Overview, Category donut progress rings, and Weekly Statistics bar chart.
- **Dynamic Sankey Budget Flow**: Total Budget source block + central asterisk hub flowing into color-coded category branches whose thicknesses reflect real database spending, with automatic overspending alerts and new branch generation.
- **Upload Expenses**: Drag-and-drop CSV and Excel (`.xlsx`) upload with column/amount validation, invalid row detection, preview table, and one-click database import, plus manual expense and income entry.
- **Transactions**: Full searchable, filterable table with inline edit and delete.
- **Category Analysis**: Category breakdown, MoM comparison, highest-spending category highlight, and custom category creation.
- **Budget Planner**: Set monthly total and category-specific budgets with live progress bars and overspending warnings.
- **AI Budget Advisor**: Python + Pandas analyzer answering questions using real transaction records.
- **Reports**: Monthly financial summaries with one-click CSV and PDF export.

## Setup & Installation

### 1. Create Virtual Environment & Install Dependencies
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure MySQL Database
1. Start your MySQL server and run the schema script:
```sql
SOURCE schema.sql;
```
(Or execute `schema.sql` in MySQL Workbench / CLI.)

2. Copy `.env.example` to `.env` and update your MySQL credentials:
```env
DB_ENGINE=mysql
DB_HOST=localhost
DB_PORT=3306
DB_NAME=expense_tracker
DB_USER=root
DB_PASSWORD=your_mysql_password
SECRET_KEY=your-secret-key
```

### 3. Run the Application
```powershell
python app.py
```
Open `http://127.0.0.1:5000` in your browser. On first run, clearly labelled demo data is seeded automatically if the database is empty.

### 4. Run Automated Tests
```powershell
pytest -v
```
