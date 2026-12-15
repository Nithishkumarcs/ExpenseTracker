import calendar as py_calendar
from datetime import date
import pandas as pd
from models import BillReminder
from services.analytics import _expenses_df, get_monthly_budget


ESSENTIAL_KEYWORDS = {
    "water": "Water",
    "metro water": "Water",
    "mobile": "Mobile Bills",
    "recharge": "Mobile Bills",
    "jio": "Mobile Bills",
    "airtel": "Mobile Bills",
    "rent": "House Rent",
    "house rent": "House Rent",
    "eb": "Electricity Bills",
    "electricity": "Electricity Bills",
    "tneb": "Electricity Bills",
    "fuel": "Fuels",
    "petrol": "Fuels",
    "diesel": "Fuels",
    "gas": "Fuels",
    "cylinder": "Fuels",
    "lpg": "Fuels",
    "wifi": "Wi-Fi & Subscription",
    "wi-fi": "Wi-Fi & Subscription",
    "internet": "Wi-Fi & Subscription",
    "fiber": "Wi-Fi & Subscription",
    "broadband": "Wi-Fi & Subscription",
    "subscription": "Wi-Fi & Subscription",
    "streaming": "Wi-Fi & Subscription",
    "netflix": "Wi-Fi & Subscription",
    "spotify": "Wi-Fi & Subscription",
    "mutual fund": "Mutual Funds",
    "mutual funds": "Mutual Funds",
    "sip": "Mutual Funds",
}


def _next_month_str(month_str: str) -> tuple[str, int, int]:
    year, month = map(int, month_str.split("-"))
    ny = year + 1 if month == 12 else year
    nm = 1 if month == 12 else month + 1
    return f"{ny:04d}-{nm:02d}", ny, nm


def _clamp_date(year: int, month: int, day: int) -> date:
    max_day = py_calendar.monthrange(year, month)[1]
    return date(year, month, min(max(1, day), max_day))


def get_predictive_alerts(user_id: int, month_str: str) -> dict:
    """Predict next month's recurring & essential expenses from BillReminders and Expense history."""
    next_m_str, ny, nm = _next_month_str(month_str)
    next_month_label = f"{py_calendar.month_abbr[nm]} {ny}"

    predicted_items = []
    covered_titles = set()

    # Reference date for calculating "Due in N days"
    today_dt = date.today()
    ref_year, ref_mon = map(int, month_str.split("-"))
    if today_dt.year == ref_year and today_dt.month == ref_mon:
        ref_date = today_dt
    else:
        max_ref_day = py_calendar.monthrange(ref_year, ref_mon)[1]
        ref_date = date(ref_year, ref_mon, min(today_dt.day, max_ref_day))

    # 1. Project recurring BillReminders (Monthly / Quarterly)
    bills = BillReminder.query.filter_by(user_id=user_id).all()
    for b in bills:
        freq = (b.frequency or "Monthly").lower()
        if freq not in ("monthly", "quarterly"):
            continue
        pred_dt = _clamp_date(ny, nm, b.due_date.day)
        amt = round(float(b.amount), 2)
        covered_titles.add(b.title.strip().lower())
        days_left = (pred_dt - ref_date).days
        predicted_items.append({
            "title": b.title,
            "category": b.bill_type,
            "predicted_amount": amt,
            "predicted_date": pred_dt.isoformat(),
            "days_left": days_left,
            "source": "Recurring Bill",
            "confidence": "High (95%)",
            "alert_message": f"Expected on {pred_dt.strftime('%d %b %Y')} — {b.frequency} {b.bill_type} bill.",
        })

    # 2. Detect recurring / essential patterns in historical Expense data via Pandas
    exp_df = _expenses_df(user_id)
    if not exp_df.empty:
        exp_df = exp_df.copy()
        exp_df["title_norm"] = exp_df["title"].str.strip().str.lower()
        exp_df["day"] = exp_df["expense_date"].dt.day

        for title_norm, grp in exp_df.groupby("title_norm"):
            if title_norm in covered_titles:
                continue
            distinct_months = grp["month"].nunique()
            matched_type = next((v for k, v in ESSENTIAL_KEYWORDS.items() if k in title_norm), None)

            if distinct_months >= 2 or matched_type:
                avg_day = int(round(grp["day"].mean()))
                pred_dt = _clamp_date(ny, nm, avg_day)
                # Use latest amount if multi-month, or mean
                latest_amt = round(float(grp.sort_values("expense_date").iloc[-1]["amount"]), 2)
                cat_name = matched_type or grp.iloc[-1]["category_name"]
                conf = "High (85%)" if distinct_months >= 2 else "Medium (75%)"
                reason = (
                    f"Detected across {distinct_months} months"
                    if distinct_months >= 2
                    else f"Essential monthly expense ({cat_name})"
                )
                days_left = (pred_dt - ref_date).days
                predicted_items.append({
                    "title": grp.iloc[-1]["title"],
                    "category": cat_name,
                    "predicted_amount": latest_amt,
                    "predicted_date": pred_dt.isoformat(),
                    "days_left": days_left,
                    "source": "Spending Pattern",
                    "confidence": conf,
                    "alert_message": f"Expected around {pred_dt.strftime('%d %b %Y')} — {reason}.",
                })

    predicted_items.sort(key=lambda x: x["predicted_date"])
    total_predicted = round(sum(i["predicted_amount"] for i in predicted_items), 2)
    monthly_budget = get_monthly_budget(user_id, month_str)
    budget_share_pct = round((total_predicted / monthly_budget) * 100.0, 1) if monthly_budget > 0 else 0.0

    if predicted_items:
        alert_summary = (
            f"Predictive Alert for {next_month_label}: {len(predicted_items)} recurring/essential expense(s) "
            f"totaling ₹{total_predicted:,.2f} ({budget_share_pct:.1f}% of your ₹{monthly_budget:,.2f} budget) "
            f"are expected next month."
        )
    else:
        alert_summary = f"No recurring expenses detected yet for {next_month_label}. Add monthly bills to enable predictions."

    return {
        "current_month": month_str,
        "next_month": next_m_str,
        "next_month_label": next_month_label,
        "total_predicted": total_predicted,
        "monthly_budget": round(monthly_budget, 2),
        "budget_share_pct": budget_share_pct,
        "count": len(predicted_items),
        "alert_summary": alert_summary,
        "predictions": predicted_items,
    }
