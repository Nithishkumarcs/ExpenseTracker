import io
from datetime import datetime
import pandas as pd
from models import db, Category, Expense

PALETTE = [
    "#9333ea", "#eab308", "#06b6d4", "#3b82f6",
    "#ec4899", "#f97316", "#14b8a6", "#6366f1", "#10b981",
]


def parse_uploaded_file(file_storage) -> dict:
    """Parse CSV or Excel file and validate columns, dates, and amounts."""
    filename = (file_storage.filename or "").lower()
    raw_bytes = file_storage.read()
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")

    if filename.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(raw_bytes))
    elif filename.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw_bytes))
    else:
        raise ValueError("Unsupported file format. Please upload a .csv or .xlsx file.")

    # Normalize column names
    df.columns = [str(c).strip().lower() for c in df.columns]
    col_aliases = {
        "expense_date": "date",
        "transaction_date": "date",
        "name": "title",
        "description": "title",
        "merchant": "title",
        "cost": "amount",
        "value": "amount",
        "note": "notes",
    }
    df = df.rename(columns={k: v for k, v in col_aliases.items() if k in df.columns and v not in df.columns})

    required = {"date", "title", "category", "amount"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}. Expected: date, title, category, amount.")

    valid_rows = []
    invalid_rows = []

    for idx, row in df.iterrows():
        row_num = int(idx) + 2  # 1-based + header
        errors = []

        raw_date = row.get("date")
        parsed_date = None
        if pd.isna(raw_date):
            errors.append("Missing date")
        else:
            try:
                parsed_date = pd.to_datetime(raw_date).date().isoformat()
            except Exception:
                errors.append(f"Invalid date '{raw_date}'")

        raw_title = str(row.get("title", "")).strip()
        if not raw_title or raw_title.lower() == "nan":
            errors.append("Missing title")

        raw_cat = str(row.get("category", "")).strip()
        if not raw_cat or raw_cat.lower() == "nan":
            raw_cat = "Other"

        raw_amt = row.get("amount")
        parsed_amt = None
        try:
            parsed_amt = float(str(raw_amt).replace("$", "").replace(",", "").strip())
            if pd.isna(parsed_amt) or parsed_amt <= 0:
                errors.append("Amount must be greater than 0")
        except Exception:
            errors.append(f"Invalid amount '{raw_amt}'")

        raw_notes = "" if pd.isna(row.get("notes")) else str(row.get("notes")).strip()

        record = {
            "row": row_num,
            "date": parsed_date or str(raw_date),
            "title": raw_title,
            "category": raw_cat,
            "amount": round(parsed_amt, 2) if parsed_amt is not None and not pd.isna(parsed_amt) else raw_amt,
            "notes": raw_notes,
            "valid": len(errors) == 0,
            "errors": errors,
        }
        if errors:
            invalid_rows.append(record)
        else:
            valid_rows.append(record)

    return {
        "total_rows": len(df),
        "valid_count": len(valid_rows),
        "invalid_count": len(invalid_rows),
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
    }


def import_valid_expenses(user_id: int, rows: list) -> dict:
    """Insert validated expense rows into database, auto-creating missing categories."""
    existing_cats = {c.name.lower(): c for c in Category.query.filter_by(user_id=user_id).all()}
    created_categories = []
    inserted = 0
    skipped_duplicates = 0

    for item in rows:
        cat_name = str(item.get("category", "Other")).strip() or "Other"
        cat = existing_cats.get(cat_name.lower())
        if not cat:
            color = PALETTE[len(existing_cats) % len(PALETTE)]
            cat = Category(user_id=user_id, name=cat_name, color=color, icon="tag")
            db.session.add(cat)
            db.session.flush()
            existing_cats[cat_name.lower()] = cat
            created_categories.append(cat_name)

        dt = datetime.strptime(item["date"], "%Y-%m-%d").date()
        amt = round(float(item["amount"]), 2)
        if amt <= 0:
            continue

        title_clean = str(item["title"]).strip()[:150]
        dup = Expense.query.filter_by(
            user_id=user_id,
            expense_date=dt,
            title=title_clean,
            amount=amt,
        ).first()
        if dup:
            skipped_duplicates += 1
            continue

        exp = Expense(
            user_id=user_id,
            category_id=cat.id,
            title=title_clean,
            amount=amt,
            expense_date=dt,
            notes=str(item.get("notes", "")),
        )
        db.session.add(exp)
        inserted += 1

    db.session.commit()
    return {
        "inserted_count": inserted,
        "skipped_duplicates": skipped_duplicates,
        "created_categories": created_categories,
    }
