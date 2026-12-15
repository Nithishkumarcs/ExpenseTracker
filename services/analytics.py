from datetime import date, timedelta
import calendar as py_calendar
import pandas as pd
from models import Expense, Income, Budget, Category, User


def _month_bounds(month_str: str):
    """Return (start_date, end_date, prev_month_str) for YYYY-MM."""
    year, month = map(int, month_str.split("-"))
    last_day = py_calendar.monthrange(year, month)[1]
    start = date(year, month, 1)
    end = date(year, month, last_day)
    prev_year = year - 1 if month == 1 else year
    prev_month = 12 if month == 1 else month - 1
    prev_str = f"{prev_year:04d}-{prev_month:02d}"
    return start, end, prev_str


def _expenses_df(user_id: int, scope: str = "family") -> pd.DataFrame:
    rows = Expense.query.filter_by(user_id=user_id).all()
    if scope == "individual":
        user = User.query.get(user_id)
        owner_name = (user.name if user else "").strip().lower()
        rows = [
            r for r in rows
            if not (r.member_name or "").strip() or (r.member_name or "").strip().lower() == owner_name
        ]
    if not rows:
        return pd.DataFrame(
            columns=["id", "title", "amount", "expense_date", "category_id", "category_name", "category_color", "category_icon", "member_name"]
        )
    data = [r.to_dict() for r in rows]
    df = pd.DataFrame(data)
    df["expense_date"] = pd.to_datetime(df["expense_date"])
    df["amount"] = df["amount"].astype(float)
    df["month"] = df["expense_date"].dt.strftime("%Y-%m")
    return df


def _incomes_df(user_id: int) -> pd.DataFrame:
    rows = Income.query.filter_by(user_id=user_id).all()
    if not rows:
        return pd.DataFrame(columns=["id", "source", "amount", "income_date"])
    data = [r.to_dict() for r in rows]
    df = pd.DataFrame(data)
    df["income_date"] = pd.to_datetime(df["income_date"])
    df["amount"] = df["amount"].astype(float)
    df["month"] = df["income_date"].dt.strftime("%Y-%m")
    return df


def get_monthly_budget(user_id: int, month_str: str) -> float:
    b = Budget.query.filter_by(user_id=user_id, category_id=None, month=month_str).first()
    if b:
        return float(b.amount)
    latest = (
        Budget.query.filter_by(user_id=user_id, category_id=None)
        .order_by(Budget.month.desc())
        .first()
    )
    if latest:
        return float(latest.amount)
    user = User.query.get(user_id)
    return float(user.monthly_limit) if user else 2500.00


def get_dashboard_summary(user_id: int, month_str: str, scope: str = "family") -> dict:
    user = User.query.get(user_id)
    _, _, prev_month_str = _month_bounds(month_str)

    exp_df = _expenses_df(user_id, scope=scope)
    inc_df = _incomes_df(user_id)

    total_income_all = float(inc_df["amount"].sum()) if not inc_df.empty else 0.0
    total_expense_all = float(exp_df["amount"].sum()) if not exp_df.empty else 0.0
    total_balance = total_income_all - total_expense_all

    cur_exp = float(exp_df[exp_df["month"] == month_str]["amount"].sum()) if not exp_df.empty else 0.0
    prev_exp = float(exp_df[exp_df["month"] == prev_month_str]["amount"].sum()) if not exp_df.empty else 0.0

    cur_inc = float(inc_df[inc_df["month"] == month_str]["amount"].sum()) if not inc_df.empty else 0.0
    prev_inc = float(inc_df[inc_df["month"] == prev_month_str]["amount"].sum()) if not inc_df.empty else 0.0

    # Prior balance for comparison
    prev_balance = total_balance - (cur_inc - cur_exp)

    def pct_change(cur, prev):
        if prev == 0:
            return 0.0 if cur == 0 else 100.0
        return round(((cur - prev) / abs(prev)) * 100.0, 1)

    monthly_limit = float(user.monthly_limit) if user else 4000.0
    monthly_budget = get_monthly_budget(user_id, month_str)
    remaining_budget = monthly_budget - cur_exp
    utilization_pct = round((cur_exp / monthly_budget) * 100.0, 1) if monthly_budget > 0 else 0.0
    limit_pct = round((cur_exp / monthly_limit) * 100.0, 1) if monthly_limit > 0 else 0.0

    return {
        "month": month_str,
        "total_balance": round(total_balance, 2),
        "balance_change_pct": pct_change(total_balance, prev_balance),
        "income": round(cur_inc, 2),
        "income_change_pct": pct_change(cur_inc, prev_inc),
        "expenses": round(cur_exp, 2),
        "expenses_change_pct": pct_change(cur_exp, prev_exp),
        "monthly_limit": round(monthly_limit, 2),
        "limit_pct": min(limit_pct, 100.0),
        "monthly_budget": round(monthly_budget, 2),
        "remaining_budget": round(remaining_budget, 2),
        "budget_utilization_pct": utilization_pct,
        "is_over_budget": cur_exp > monthly_budget,
        "over_budget_amount": round(max(0.0, cur_exp - monthly_budget), 2),
    }


def get_sankey_data(user_id: int, month_str: str, period: str = "month", scope: str = "family") -> dict:
    exp_df = _expenses_df(user_id, scope=scope)
    monthly_budget = get_monthly_budget(user_id, month_str)

    if period == "all":
        filtered = exp_df
        if not exp_df.empty:
            months_present = exp_df["month"].unique().tolist()
            total_budget = sum(get_monthly_budget(user_id, m) for m in months_present)
        else:
            total_budget = monthly_budget
    else:
        filtered = exp_df[exp_df["month"] == month_str] if not exp_df.empty else exp_df
        total_budget = monthly_budget

    categories = Category.query.filter_by(user_id=user_id).all()
    cat_budgets = {
        b.category_id: float(b.amount)
        for b in Budget.query.filter_by(user_id=user_id, month=month_str).filter(Budget.category_id.isnot(None)).all()
    }

    branches = []
    if not filtered.empty:
        grouped = (
            filtered.groupby(["category_id", "category_name", "category_color"], as_index=False)["amount"]
            .sum()
            .sort_values("amount", ascending=False)
        )
        for _, row in grouped.iterrows():
            cid = int(row["category_id"])
            amt = round(float(row["amount"]), 2)
            cb = cat_budgets.get(cid)
            branches.append({
                "category_id": cid,
                "name": row["category_name"],
                "color": row["category_color"],
                "amount": amt,
                "budget": cb,
                "over_budget": bool(cb is not None and amt > cb),
                "over_amount": round(amt - cb, 2) if cb is not None and amt > cb else 0.0,
            })

    total_spent = round(sum(b["amount"] for b in branches), 2)
    overspent_amount = round(max(0.0, total_spent - total_budget), 2)

    # Identify highest over-budget category for the Sankey insight caption
    over_cats = [b for b in branches if b["over_budget"]]
    if overspent_amount > 0:
        insight = (
            f"Total spending (₹{total_spent:,.2f}) exceeds your ₹{total_budget:,.2f} budget "
            f"by ₹{overspent_amount:,.2f}."
        )
    elif over_cats:
        top_over = max(over_cats, key=lambda x: x["over_amount"])
        suggested_bump = max(20, int(round(top_over["over_amount"] / 4.0, -1)))
        insight = (
            f"You're over budget on {top_over['name']} category. "
            f"Consider increasing your weekly budget by ₹{suggested_bump} for better progress."
        )
    elif branches:
        top_cat = branches[0]
        insight = (
            f"{top_cat['name']} is your top spending branch at ₹{top_cat['amount']:,.2f} "
            f"out of ₹{total_budget:,.2f} total budget."
        )
    else:
        insight = "No expenses recorded for this period yet. Add or upload expenses to see category flows."

    return {
        "month": month_str,
        "period": period,
        "total_budget": round(total_budget, 2),
        "total_spent": total_spent,
        "remaining_budget": round(total_budget - total_spent, 2),
        "is_over_budget": overspent_amount > 0,
        "overspent_amount": overspent_amount,
        "branches": branches,
        "all_categories": [c.to_dict() for c in categories],
        "insight": insight,
    }


def get_spending_trend(user_id: int, month_str: str, period: str = "week", scope: str = "family") -> dict:
    exp_df = _expenses_df(user_id, scope=scope)
    year, month = map(int, month_str.split("-"))
    last_day = py_calendar.monthrange(year, month)[1]
    ref_end = date(year, month, min(12, last_day))

    if exp_df.empty:
        return {"period": period, "labels": [], "values": [], "peak_label": "", "peak_value": 0.0}

    if period == "year":
        year_df = exp_df[exp_df["expense_date"].dt.year == year]
        labels = [py_calendar.month_abbr[m] for m in range(1, 13)]
        values = []
        for m in range(1, 13):
            val = float(year_df[year_df["expense_date"].dt.month == m]["amount"].sum())
            values.append(round(val, 2))
    elif period == "month":
        start_d = pd.Timestamp(date(year, month, 1))
        end_d = pd.Timestamp(date(year, month, last_day))
        m_df = exp_df[(exp_df["expense_date"] >= start_d) & (exp_df["expense_date"] <= end_d)]
        max_day = int(m_df["expense_date"].dt.day.max()) if not m_df.empty else min(12, last_day)
        daily = m_df.groupby(m_df["expense_date"].dt.day)["amount"].sum()
        labels = [f"{py_calendar.month_abbr[month]} {d}" for d in range(1, max_day + 1)]
        values = [round(float(daily.get(d, 0.0)), 2) for d in range(1, max_day + 1)]
    else:  # week
        # Last 7 days ending at max expense date in month or ref_end
        m_df = exp_df[exp_df["month"] == month_str]
        if not m_df.empty:
            anchor = m_df["expense_date"].max().date()
        else:
            anchor = ref_end
        days = [anchor - timedelta(days=i) for i in range(6, -1, -1)]
        labels = [d.strftime("%b, %d") for d in days]
        values = []
        for d in days:
            val = float(exp_df[exp_df["expense_date"].dt.date == d]["amount"].sum())
            values.append(round(val, 2))

    peak_idx = int(pd.Series(values).idxmax()) if values and max(values) > 0 else 0
    return {
        "period": period,
        "labels": labels,
        "values": values,
        "peak_label": labels[peak_idx] if labels else "",
        "peak_value": values[peak_idx] if values else 0.0,
    }


def get_category_analysis(user_id: int, month_str: str, period: str = "month", scope: str = "family") -> dict:
    exp_df = _expenses_df(user_id, scope=scope)
    _, _, prev_month_str = _month_bounds(month_str)

    if period == "week" and not exp_df.empty:
        m_df = exp_df[exp_df["month"] == month_str]
        anchor = m_df["expense_date"].max().date() if not m_df.empty else date.today()
        start_w = pd.Timestamp(anchor - timedelta(days=6))
        end_w = pd.Timestamp(anchor)
        filtered = exp_df[(exp_df["expense_date"] >= start_w) & (exp_df["expense_date"] <= end_w)]
    elif period == "all":
        filtered = exp_df
    else:
        filtered = exp_df[exp_df["month"] == month_str] if not exp_df.empty else exp_df

    prev_df = exp_df[exp_df["month"] == prev_month_str] if not exp_df.empty else exp_df

    total_spent = float(filtered["amount"].sum()) if not filtered.empty else 0.0
    prev_map = (
        prev_df.groupby("category_name")["amount"].sum().to_dict()
        if not prev_df.empty
        else {}
    )

    items = []
    if not filtered.empty:
        grouped = (
            filtered.groupby(["category_id", "category_name", "category_color"], as_index=False)["amount"]
            .sum()
            .sort_values("amount", ascending=False)
        )
        for _, row in grouped.iterrows():
            amt = round(float(row["amount"]), 2)
            pct = round((amt / total_spent) * 100.0, 1) if total_spent > 0 else 0.0
            prev_amt = float(prev_map.get(row["category_name"], 0.0))
            mom_change = round(((amt - prev_amt) / prev_amt) * 100.0, 1) if prev_amt > 0 else (100.0 if amt > 0 else 0.0)
            items.append({
                "category_id": int(row["category_id"]),
                "name": row["category_name"],
                "color": row["category_color"],
                "amount": amt,
                "percentage": pct,
                "prev_month_amount": round(prev_amt, 2),
                "mom_change_pct": mom_change,
            })

    highest = items[0] if items else None
    return {
        "month": month_str,
        "period": period,
        "total_spent": round(total_spent, 2),
        "highest_category": highest,
        "categories": items,
    }


def get_weekly_statistics(user_id: int, month_str: str, scope: str = "family") -> dict:
    exp_df = _expenses_df(user_id, scope=scope)
    inc_df = _incomes_df(user_id)

    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    exp_by_day = [0.0] * 7
    inc_by_day = [0.0] * 7

    if not exp_df.empty:
        m_exp = exp_df[exp_df["month"] == month_str].copy()
        if not m_exp.empty:
            m_exp["dow"] = m_exp["expense_date"].dt.dayofweek
            grouped = m_exp.groupby("dow")["amount"].sum()
            for dow, val in grouped.items():
                exp_by_day[int(dow)] = round(float(val), 2)

    if not inc_df.empty:
        m_inc = inc_df[inc_df["month"] == month_str].copy()
        if not m_inc.empty:
            m_inc["dow"] = m_inc["income_date"].dt.dayofweek
            grouped = m_inc.groupby("dow")["amount"].sum()
            for dow, val in grouped.items():
                inc_by_day[int(dow)] = round(float(val), 2)

    return {
        "month": month_str,
        "labels": day_names,
        "expenses": exp_by_day,
        "income": inc_by_day,
    }


def get_calendar_activity(user_id: int, month_str: str, scope: str = "family") -> dict:
    exp_df = _expenses_df(user_id, scope=scope)
    inc_df = _incomes_df(user_id)

    days = {}
    if not exp_df.empty:
        m_exp = exp_df[exp_df["month"] == month_str]
        for dt_str, grp in m_exp.groupby(m_exp["expense_date"].dt.strftime("%Y-%m-%d")):
            days.setdefault(dt_str, {"expense_total": 0.0, "income_total": 0.0, "count": 0})
            days[dt_str]["expense_total"] = round(float(grp["amount"].sum()), 2)
            days[dt_str]["count"] += int(len(grp))

    if not inc_df.empty:
        m_inc = inc_df[inc_df["month"] == month_str]
        for dt_str, grp in m_inc.groupby(m_inc["income_date"].dt.strftime("%Y-%m-%d")):
            days.setdefault(dt_str, {"expense_total": 0.0, "income_total": 0.0, "count": 0})
            days[dt_str]["income_total"] = round(float(grp["amount"].sum()), 2)
            days[dt_str]["count"] += int(len(grp))

    return {"month": month_str, "days": days}
