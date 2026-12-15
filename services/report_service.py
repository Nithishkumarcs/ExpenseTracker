import io
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from services.analytics import (
    _expenses_df,
    _incomes_df,
    get_dashboard_summary,
    get_category_analysis,
)


def build_report_data(user_id: int, month_str: str) -> dict:
    summary = get_dashboard_summary(user_id, month_str)
    cat_analysis = get_category_analysis(user_id, month_str, period="month")
    exp_df = _expenses_df(user_id)
    inc_df = _incomes_df(user_id)

    m_exp = exp_df[exp_df["month"] == month_str] if not exp_df.empty else exp_df
    m_inc = inc_df[inc_df["month"] == month_str] if not inc_df.empty else inc_df

    expenses_list = []
    if not m_exp.empty:
        for _, r in m_exp.sort_values("expense_date", ascending=False).iterrows():
            expenses_list.append({
                "date": r["expense_date"].strftime("%Y-%m-%d"),
                "title": r["title"],
                "category": r["category_name"],
                "amount": round(float(r["amount"]), 2),
            })

    incomes_list = []
    if not m_inc.empty:
        for _, r in m_inc.sort_values("income_date", ascending=False).iterrows():
            incomes_list.append({
                "date": r["income_date"].strftime("%Y-%m-%d"),
                "source": r["source"],
                "amount": round(float(r["amount"]), 2),
            })

    return {
        "month": month_str,
        "summary": summary,
        "categories": cat_analysis["categories"],
        "expenses": expenses_list,
        "incomes": incomes_list,
    }


def export_report_csv(user_id: int, month_str: str) -> bytes:
    report = build_report_data(user_id, month_str)
    rows = []
    for e in report["expenses"]:
        rows.append({"Type": "Expense", "Date": e["date"], "Title": e["title"], "Category": e["category"], "Amount": e["amount"]})
    for i in report["incomes"]:
        rows.append({"Type": "Income", "Date": i["date"], "Title": i["source"], "Category": "Income", "Amount": i["amount"]})

    df = pd.DataFrame(rows, columns=["Type", "Date", "Title", "Category", "Amount"])
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


def export_report_pdf(user_id: int, month_str: str) -> bytes:
    report = build_report_data(user_id, month_str)
    s = report["summary"]

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=f"Expense Report {month_str}")
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"Expense Tracker & Budget Advisor - Monthly Report ({month_str})", styles["Title"]))
    elements.append(Spacer(1, 12))

    summary_rows = [
        ["Metric", "Value"],
        ["Total Balance", f"Rs. {s['total_balance']:,.2f}"],
        ["Monthly Income", f"Rs. {s['income']:,.2f}"],
        ["Monthly Expenses", f"Rs. {s['expenses']:,.2f}"],
        ["Monthly Budget", f"Rs. {s['monthly_budget']:,.2f}"],
        ["Remaining Budget", f"Rs. {s['remaining_budget']:,.2f}"],
        ["Budget Utilization", f"{s['budget_utilization_pct']:.1f}%"],
    ]
    t1 = Table(summary_rows, colWidths=[220, 200])
    t1.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4c1d95")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t1)
    elements.append(Spacer(1, 18))

    elements.append(Paragraph("Category Breakdown", styles["Heading2"]))
    cat_rows = [["Category", "Spent", "Share %"]]
    for c in report["categories"]:
        cat_rows.append([c["name"], f"Rs. {c['amount']:,.2f}", f"{c['percentage']:.1f}%"])
    if len(cat_rows) == 1:
        cat_rows.append(["No expenses recorded", "Rs. 0.00", "0.0%"])

    t2 = Table(cat_rows, colWidths=[180, 120, 120])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#6d28d9")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    elements.append(t2)
    elements.append(Spacer(1, 18))

    elements.append(Paragraph("Expense Transactions", styles["Heading2"]))
    exp_rows = [["Date", "Title", "Category", "Amount"]]
    for e in report["expenses"][:40]:
        exp_rows.append([e["date"], e["title"], e["category"], f"Rs. {e['amount']:,.2f}"])
    if len(exp_rows) == 1:
        exp_rows.append(["-", "No expenses", "-", "Rs. 0.00"])

    t3 = Table(exp_rows, colWidths=[90, 180, 100, 90])
    t3.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312e81")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(t3)

    doc.build(elements)
    return buf.getvalue()
