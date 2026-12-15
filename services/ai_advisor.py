import os
import re
import pandas as pd
import requests
from models import BillReminder, Savings, FamilyMember
from services.analytics import (
    _expenses_df,
    _incomes_df,
    _month_bounds,
    get_dashboard_summary,
    get_category_analysis,
)
from services.predictive_service import get_predictive_alerts


def get_ai_insights_card(user_id: int, month_str: str) -> dict:
    """Compute real-data summary for the dashboard AI Insights panel."""
    summary = get_dashboard_summary(user_id, month_str)
    cat_data = get_category_analysis(user_id, month_str, period="month")

    pct = summary["budget_utilization_pct"]
    remaining = summary["remaining_budget"]
    budget = summary["monthly_budget"]
    spent = summary["expenses"]
    top_cat = cat_data["highest_category"]

    if budget <= 0:
        headline = f"You've spent ₹{spent:,.2f} this month."
        status = "Set a monthly budget to track utilization."
        recommendation = "Head to Budget Planner to set a monthly spending target."
    elif summary["is_over_budget"]:
        over_amt = summary["over_budget_amount"]
        headline = f"You've spent {pct:.0f}% of your budget (₹{over_amt:,.2f} over limit)."
        status = "Your spending has exceeded the budget!"
        if top_cat:
            recommendation = (
                f"{top_cat['name']} accounts for {top_cat['percentage']:.0f}% (₹{top_cat['amount']:,.2f}) "
                f"of your spending. Trim discretionary {top_cat['name']} costs first."
            )
        else:
            recommendation = "Review recent high-value transactions and adjust your monthly budget."
    elif pct >= 85:
        headline = f"You've spent {pct:.0f}% of your budget with ₹{remaining:,.2f} left this month."
        status = "Approaching monthly budget limit!"
        recommendation = (
            f"Keep daily spending under ₹{max(0, remaining / 10):,.2f} and watch {top_cat['name']}."
            if top_cat
            else "Slow down non-essential spending for the rest of the month."
        )
    else:
        headline = f"You've spent {pct:.0f}% of your budget with ₹{remaining:,.2f} left this month."
        status = "Your spending is on track!"
        if top_cat:
            recommendation = (
                f"Top category is {top_cat['name']} (₹{top_cat['amount']:,.2f}). "
                f"Saving 10% there adds ₹{top_cat['amount'] * 0.1:,.2f} to your balance."
            )
        else:
            recommendation = "Great start! Log expenses or upload a CSV to unlock deeper insights."

    return {
        "month": month_str,
        "utilization_pct": round(pct, 1),
        "remaining_budget": round(remaining, 2),
        "headline": headline,
        "status": status,
        "recommendation": recommendation,
        "is_over_budget": summary["is_over_budget"],
    }


def _try_llm_answer(user_id: int, month_str: str, question: str, summary: dict, cat_data: dict, cur_exp_df: pd.DataFrame) -> str | None:
    """If GROQ_API_KEY or GEMINI_API_KEY is configured, answer using real transaction context."""
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not groq_key and not gemini_key:
        return None

    cats_str = ", ".join(f"{c['name']}: ₹{c['amount']:,.2f} ({c['percentage']}%)" for c in cat_data.get("categories", []))
    tx_lines = []
    if not cur_exp_df.empty:
        for _, r in cur_exp_df.sort_values("expense_date", ascending=False).head(30).iterrows():
            who = f" [{r['member_name']}]" if r.get("member_name") else ""
            tx_lines.append(f"{r['expense_date'].strftime('%Y-%m-%d')} | {r['title']} | {r['category_name']} | ₹{r['amount']:,.2f}{who}")

    bills = BillReminder.query.filter_by(user_id=user_id, status="pending").all()
    bills_str = ", ".join(f"{b.title}: ₹{float(b.amount):,.2f} (due {b.due_date})" for b in bills) or "None"

    savs = Savings.query.filter_by(user_id=user_id).all()
    sav_str = ", ".join(f"{s.title} ({s.savings_type}): ₹{float(s.amount):,.2f}" for s in savs) or "None"

    members = FamilyMember.query.filter_by(user_id=user_id).all()
    fam_str = ", ".join(f"{m.name} ({m.relation})" for m in members) or "Owner only"

    context = (
        f"Month: {month_str}\n"
        f"Income: ₹{summary['income']:,.2f}, Expenses: ₹{summary['expenses']:,.2f}, "
        f"Monthly Budget: ₹{summary['monthly_budget']:,.2f}, Remaining Budget: ₹{summary['remaining_budget']:,.2f}\n"
        f"Category Totals: {cats_str or 'None'}\n"
        f"Pending Bills: {bills_str}\n"
        f"Savings: {sav_str}\n"
        f"Family Members: {fam_str}\n"
        f"Recent Expenses:\n" + ("\n".join(tx_lines) if tx_lines else "None")
    )
    sys_prompt = (
        "You are an accurate personal finance & budget advisor. Answer ONLY using the provided real transaction data. "
        "Always quote exact ₹ amounts from the data, be concise, and never invent numbers."
    )

    try:
        if groq_key:
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": f"Data:\n{context}\n\nQuestion: {question}"},
                    ],
                    "temperature": 0.2,
                },
                timeout=12,
            )
            if resp.ok:
                return resp.json()["choices"][0]["message"]["content"].strip()

        if gemini_key:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}",
                json={
                    "contents": [{"parts": [{"text": f"{sys_prompt}\n\nData:\n{context}\n\nQuestion: {question}"}]}],
                },
                timeout=12,
            )
            if resp.ok:
                return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None
    return None


def answer_uploaded_rows_question(rows: list, question: str) -> dict:
    """Analyze parsed (not-yet-saved) CSV/Excel rows using Groq LLM or Pandas."""
    df = pd.DataFrame(rows)
    if df.empty:
        return {"answer": "No valid rows found in the uploaded file.", "highlights": [], "metrics": {}}

    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    df["category"] = df["category"].astype(str).str.strip()
    df["title"] = df["title"].astype(str).str.strip()
    df["date"] = df["date"].astype(str).str.strip()

    total_amt = float(df["amount"].sum())
    cat_grp = df.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    cats_list = [
        {"name": r["category"], "amount": round(float(r["amount"]), 2), "pct": round((float(r["amount"]) / total_amt) * 100.0, 1) if total_amt > 0 else 0.0}
        for _, r in cat_grp.iterrows()
    ]

    # Try Groq / Gemini LLM on the parsed file data
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if groq_key or gemini_key:
        cats_str = ", ".join(f"{c['name']}: ₹{c['amount']:,.2f} ({c['pct']}%)" for c in cats_list)
        row_lines = [
            f"{r['date']} | {r['title']} | {r['category']} | ₹{float(r['amount']):,.2f}"
            for _, r in df.head(60).iterrows()
        ]
        context = (
            f"Uploaded File Summary (Not yet saved to DB):\n"
            f"Total Rows: {len(df)}, Total Amount: ₹{total_amt:,.2f}\n"
            f"Category Breakdown: {cats_str}\n"
            f"Rows:\n" + "\n".join(row_lines)
        )
        sys_prompt = (
            "You are an accurate financial analyst. Answer the user's question ONLY using the provided uploaded file rows. "
            "Quote exact ₹ amounts and row details from the file."
        )
        try:
            if groq_key:
                resp = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={
                        "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": f"{context}\n\nQuestion: {question}"},
                        ],
                        "temperature": 0.2,
                    },
                    timeout=12,
                )
                if resp.ok:
                    return {
                        "answer": resp.json()["choices"][0]["message"]["content"].strip(),
                        "highlights": [f"File Total: ₹{total_amt:,.2f}", f"Rows: {len(df)}"],
                        "metrics": {},
                    }
        except Exception:
            pass

    # Local Pandas fallback on uploaded rows
    q = (question or "").strip().lower()
    matched_cat = next((c for c in cats_list if re.search(rf"\b{re.escape(c['name'].lower())}\b", q)), None)
    if matched_cat:
        sub = df[df["category"].str.lower() == matched_cat["name"].lower()]
        lines = [f"- {r['date']}: **{r['title']}** — ₹{float(r['amount']):,.2f}" for _, r in sub.head(8).iterrows()]
        ans = (
            f"In the uploaded file, **{matched_cat['name']}** totals **₹{matched_cat['amount']:,.2f}** "
            f"({matched_cat['pct']}% of ₹{total_amt:,.2f} across {len(sub)} row(s)):\n" + "\n".join(lines)
        )
        return {"answer": ans, "highlights": [f"{matched_cat['name']}: ₹{matched_cat['amount']:,.2f}"], "metrics": {}}

    if any(k in q for k in ["highest", "most", "top", "biggest"]):
        top = cats_list[0]
        return {
            "answer": f"The highest spending category in the uploaded file is **{top['name']}** at **₹{top['amount']:,.2f}** ({top['pct']}% of ₹{total_amt:,.2f}).",
            "highlights": [f"Top: {top['name']} (₹{top['amount']:,.2f})"],
            "metrics": {},
        }

    cat_summary = "\n".join(f"- **{c['name']}**: ₹{c['amount']:,.2f} ({c['pct']}%)" for c in cats_list[:6])
    return {
        "answer": f"**Uploaded File Analysis** ({len(df)} valid rows, Total: **₹{total_amt:,.2f}**):\n{cat_summary}",
        "highlights": [f"Total: ₹{total_amt:,.2f}", f"Rows: {len(df)}"],
        "metrics": {},
    }


def answer_advisor_question(user_id: int, month_str: str, question: str) -> dict:
    """Analyze real Pandas DataFrames of user transactions to answer budget questions."""
    q = (question or "").strip().lower()
    summary = get_dashboard_summary(user_id, month_str)
    cat_data = get_category_analysis(user_id, month_str, period="month")
    exp_df = _expenses_df(user_id)
    inc_df = _incomes_df(user_id)
    _, _, prev_month_str = _month_bounds(month_str)

    cur_exp_df = exp_df[exp_df["month"] == month_str] if not exp_df.empty else exp_df
    prev_exp_df = exp_df[exp_df["month"] == prev_month_str] if not exp_df.empty else exp_df

    if cur_exp_df.empty and inc_df.empty:
        return {
            "answer": "There are no recorded transactions for this period yet. Add an expense or upload a CSV/Excel file so I can analyze your real spending data.",
            "highlights": [],
            "metrics": summary,
        }

    # Optional External LLM (Groq / Gemini) with real transaction context
    llm_reply = _try_llm_answer(user_id, month_str, question, summary, cat_data, cur_exp_df)
    if llm_reply:
        return {"answer": llm_reply, "highlights": [], "metrics": summary}

    # 0. Savings Goal / Target Amount ("i need 15000 for next month ... what can do?")
    num_match = re.search(r"(?:rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d+)?)", q)
    is_goal_query = num_match and any(
        k in q for k in ["need", "save", "goal", "target", "next month", "required", "want", "collect", "arrange"]
    )
    if is_goal_query:
        target_amt = float(num_match.group(1).replace(",", ""))
        pending_bills = BillReminder.query.filter_by(user_id=user_id, status="pending").all()
        pending_bills_total = round(sum(float(b.amount) for b in pending_bills), 2)

        income = summary["income"]
        spent = summary["expenses"]
        net_cashflow = round(income - spent, 2)
        available_after_bills = round(net_cashflow - pending_bills_total, 2)
        shortfall = round(max(0.0, target_amt - available_after_bills), 2)
        cats = cat_data["categories"]

        if shortfall > 0:
            # Build concrete per-category reduction plan to cover the shortfall
            reduction_lines = []
            remaining_to_cut = shortfall
            for c in cats[:4]:
                if remaining_to_cut <= 0:
                    break
                suggested_cut = round(min(c["amount"] * 0.5, remaining_to_cut), 2)
                if suggested_cut > 0:
                    reduction_lines.append(
                        f"- Reduce **{c['name']}** (currently ₹{c['amount']:,.2f}) by **₹{suggested_cut:,.2f}**"
                    )
                    remaining_to_cut = round(remaining_to_cut - suggested_cut, 2)

            plan_text = "\n".join(reduction_lines) if reduction_lines else "- Avoid non-essential spending and log additional income."
            ans = (
                f"**Goal Plan for ₹{target_amt:,.2f}**:\n"
                f"- **Monthly Income**: ₹{income:,.2f}\n"
                f"- **Spent So Far**: ₹{spent:,.2f}\n"
                f"- **Pending Bills**: ₹{pending_bills_total:,.2f} ({len(pending_bills)} unpaid)\n"
                f"- **Available Surplus After Bills**: ₹{available_after_bills:,.2f}\n"
                f"- **Shortfall Needed**: **₹{shortfall:,.2f}**\n\n"
                f"To arrange the remaining **₹{shortfall:,.2f}**, reduce your spending as follows:\n{plan_text}"
            )
            if remaining_to_cut > 0:
                ans += f"\n- You still need **₹{remaining_to_cut:,.2f}** more—consider adding extra income or lowering your next month's budget."
            highlights = [
                f"Target: ₹{target_amt:,.2f}",
                f"Available: ₹{available_after_bills:,.2f}",
                f"Reduce by: ₹{shortfall:,.2f}",
            ]
        else:
            surplus_left = round(available_after_bills - target_amt, 2)
            top_cat = cats[0] if cats else None
            tip = (
                f" To keep a bigger safety buffer, trimming **{top_cat['name']}** (₹{top_cat['amount']:,.2f}) by 15% saves an extra **₹{top_cat['amount'] * 0.15:,.2f}**."
                if top_cat
                else ""
            )
            ans = (
                f"**Goal Plan for ₹{target_amt:,.2f}**:\n"
                f"- **Monthly Income**: ₹{income:,.2f}\n"
                f"- **Spent So Far**: ₹{spent:,.2f}\n"
                f"- **Pending Bills**: ₹{pending_bills_total:,.2f} ({len(pending_bills)} unpaid)\n"
                f"- **Available Surplus After Bills**: ₹{available_after_bills:,.2f}\n\n"
                f"You can comfortably set aside **₹{target_amt:,.2f}** for next month and still have **₹{surplus_left:,.2f}** left as buffer.{tip}"
            )
            highlights = [
                f"Target: ₹{target_amt:,.2f}",
                f"Available: ₹{available_after_bills:,.2f}",
                f"Buffer Left: ₹{surplus_left:,.2f}",
            ]

        return {"answer": ans, "highlights": highlights, "metrics": summary}

    # 0b. Pending Bills query
    if re.search(r"\b(bills?|eb|recharge|rent|due|pending)\b", q):
        pending_bills = BillReminder.query.filter_by(user_id=user_id, status="pending").order_by(BillReminder.due_date.asc()).all()
        if not pending_bills:
            return {"answer": "You have no pending bill reminders right now.", "highlights": [], "metrics": summary}
        total_due = sum(float(b.amount) for b in pending_bills)
        lines = [f"- **{b.title}** ({b.bill_type}): ₹{float(b.amount):,.2f} — due {b.due_date.isoformat()}" for b in pending_bills]
        ans = f"You have **{len(pending_bills)} pending bill(s)** totaling **₹{total_due:,.2f}**:\n" + "\n".join(lines)
        return {"answer": ans, "highlights": [f"Pending Bills: ₹{total_due:,.2f}"], "metrics": summary}

    # 0c. Predictive Future Expenses query
    if any(k in q for k in ["predict", "future", "upcoming", "forecast", "next month expense", "next month bill"]):
        pred = get_predictive_alerts(user_id, month_str)
        if not pred["predictions"]:
            return {"answer": pred["alert_summary"], "highlights": [], "metrics": summary}
        lines = [
            f"- **{p['title']}** ({p['category']}): ₹{p['predicted_amount']:,.2f} — expected **{p['predicted_date']}** [{p['confidence']}]"
            for p in pred["predictions"][:6]
        ]
        ans = (
            f"**Predictive Expense Alert for {pred['next_month_label']}**:\n"
            f"Total predicted mandatory/recurring expenses: **₹{pred['total_predicted']:,.2f}** "
            f"({pred['budget_share_pct']:.1f}% of your ₹{pred['monthly_budget']:,.2f} budget).\n\n"
            + "\n".join(lines)
        )
        return {
            "answer": ans,
            "highlights": [f"{pred['next_month_label']} Predicted: ₹{pred['total_predicted']:,.2f}", f"Items: {pred['count']}"],
            "metrics": summary,
        }

    # 0d. Specific Category lookup (e.g., "what is my food expense this month")
    if cat_data["categories"]:
        matched_cat = next(
            (c for c in cat_data["categories"] if re.search(rf"\b{re.escape(c['name'].lower())}\b", q)),
            None,
        )
        if matched_cat:
            cat_rows = cur_exp_df[cur_exp_df["category_name"].str.lower() == matched_cat["name"].lower()]
            tx_list = [
                f"- {r['expense_date'].strftime('%Y-%m-%d')}: **{r['title']}** — ₹{r['amount']:,.2f}"
                for _, r in cat_rows.sort_values("expense_date", ascending=False).head(5).iterrows()
            ]
            mom = f" ({matched_cat['mom_change_pct']:+.1f}% vs {prev_month_str})" if matched_cat["prev_month_amount"] > 0 else ""
            ans = (
                f"Your **{matched_cat['name']}** expense in **{month_str}** is **₹{matched_cat['amount']:,.2f}** "
                f"({matched_cat['percentage']:.1f}% of total spending){mom}.\n\n"
                + ("\n".join(tx_list) if tx_list else "")
            )
            return {
                "answer": ans.strip(),
                "highlights": [f"{matched_cat['name']}: ₹{matched_cat['amount']:,.2f}", f"Share: {matched_cat['percentage']}%"],
                "metrics": summary,
            }

    # 0e. Family member spending lookup
    members = FamilyMember.query.filter_by(user_id=user_id).all()
    matched_member = next((m for m in members if re.search(rf"\b{re.escape(m.name.lower())}\b", q)), None)
    if matched_member and not cur_exp_df.empty and "member_name" in cur_exp_df.columns:
        m_rows = cur_exp_df[cur_exp_df["member_name"].fillna("").str.lower() == matched_member.name.lower()]
        m_total = float(m_rows["amount"].sum()) if not m_rows.empty else 0.0
        ans = f"**{matched_member.name}** ({matched_member.relation}) spent **₹{m_total:,.2f}** across {len(m_rows)} transaction(s) in {month_str}."
        return {"answer": ans, "highlights": [f"{matched_member.name}: ₹{m_total:,.2f}"], "metrics": summary}

    # 0f. Savings query
    if re.search(r"\b(savings?|saved|sip|mutual funds?)\b", q):
        sav_rows = Savings.query.filter_by(user_id=user_id).all()
        total_sav = sum(float(s.amount) for s in sav_rows)
        if sav_rows:
            lines = [f"- **{s.title}** ({s.savings_type}): ₹{float(s.amount):,.2f}" for s in sav_rows[:5]]
            ans = f"Your total recorded savings across {len(sav_rows)} entry/entries is **₹{total_sav:,.2f}**:\n" + "\n".join(lines)
            return {"answer": ans, "highlights": [f"Total Saved: ₹{total_sav:,.2f}"], "metrics": summary}

    # 0g. Merchant / Expense Title keyword lookup (e.g., "how much did I spend on walmart / swiggy")
    if not cur_exp_df.empty:
        q_tokens = [t for t in re.findall(r"[a-z0-9]+", q) if len(t) >= 3 and t not in {"what", "how", "much", "this", "month", "expense", "expenses", "spent", "spend", "did", "for", "the", "and", "with", "have", "total"}]
        for tok in q_tokens:
            hits = cur_exp_df[cur_exp_df["title"].str.lower().str.contains(tok, regex=False)]
            if not hits.empty:
                tot = float(hits["amount"].sum())
                lines = [f"- {r['expense_date'].strftime('%Y-%m-%d')}: **{r['title']}** ({r['category_name']}) — ₹{r['amount']:,.2f}" for _, r in hits.head(5).iterrows()]
                ans = f"Found **{len(hits)}** expense(s) matching **'{tok}'** in {month_str} totaling **₹{tot:,.2f}**:\n" + "\n".join(lines)
                return {"answer": ans, "highlights": [f"Total: ₹{tot:,.2f}"], "metrics": summary}

    # 1. Where am I spending the most?
    if any(k in q for k in ["most", "highest", "top", "biggest", "where"]):
        cats = cat_data["categories"]
        if not cats:
            return {"answer": f"No expenses found for {month_str}.", "highlights": [], "metrics": summary}
        top = cats[0]
        runner_up = cats[1] if len(cats) > 1 else None
        top_merchants = (
            cur_exp_df[cur_exp_df["category_name"] == top["name"]]
            .groupby("title")["amount"]
            .sum()
            .sort_values(ascending=False)
            .head(3)
        )
        merchant_str = ", ".join(f"{m} (₹{v:,.2f})" for m, v in top_merchants.items())
        ans = (
            f"In {month_str}, your highest spending category is **{top['name']}** at **₹{top['amount']:,.2f}** "
            f"({top['percentage']:.1f}% of your ₹{summary['expenses']:,.2f} total expenses)."
        )
        if merchant_str:
            ans += f" Top expenses in {top['name']}: {merchant_str}."
        if runner_up:
            ans += f" Second highest is **{runner_up['name']}** at **₹{runner_up['amount']:,.2f}** ({runner_up['percentage']:.1f}%)."
        return {
            "answer": ans,
            "highlights": [f"{c['name']}: ₹{c['amount']:,.2f} ({c['percentage']}%)" for c in cats[:4]],
            "metrics": summary,
        }

    # 2. Which category has increased this month?
    if any(k in q for k in ["increase", "increased", "spike", "unusual", "jump", "more than last"]):
        cats = cat_data["categories"]
        increased = [c for c in cats if c["mom_change_pct"] > 0 and c["prev_month_amount"] > 0]
        new_cats = [c for c in cats if c["prev_month_amount"] == 0 and c["amount"] > 0]
        increased.sort(key=lambda x: x["amount"] - x["prev_month_amount"], reverse=True)

        if not increased and not new_cats:
            ans = f"No category showed a month-over-month increase compared to {prev_month_str}."
            highlights = []
        else:
            parts = []
            highlights = []
            for c in increased[:3]:
                diff = round(c["amount"] - c["prev_month_amount"], 2)
                parts.append(
                    f"**{c['name']}** rose by **+₹{diff:,.2f}** (+{c['mom_change_pct']:.1f}%, "
                    f"from ₹{c['prev_month_amount']:,.2f} to ₹{c['amount']:,.2f})"
                )
                highlights.append(f"{c['name']}: +{c['mom_change_pct']:.1f}% (₹{diff:,.2f})")
            for c in new_cats[:2]:
                parts.append(f"**{c['name']}** is a new spending category this month (₹{c['amount']:,.2f})")
                highlights.append(f"{c['name']}: New (₹{c['amount']:,.2f})")
            ans = f"Comparing {month_str} against {prev_month_str}: " + "; ".join(parts) + "."
            if any(k in q for k in ["reduce", "save", "cut", "control", "lower"]):
                rec_lines = [
                    f"- Trim **{c['name']}** back toward last month's level (₹{c['prev_month_amount']:,.2f}) to save **₹{c['amount'] - c['prev_month_amount']:,.2f}/mo**"
                    for c in increased[:3]
                ]
                if rec_lines:
                    ans += "\n\n**How to reduce these spikes:**\n" + "\n".join(rec_lines)
        return {"answer": ans, "highlights": highlights, "metrics": summary}

    # 3. Am I exceeding my budget?
    if any(k in q for k in ["exceed", "over budget", "limit", "budget left", "remaining"]):
        if summary["is_over_budget"]:
            ans = (
                f"Yes, you are currently **over your monthly budget** of **₹{summary['monthly_budget']:,.2f}**. "
                f"You have spent **₹{summary['expenses']:,.2f}** ({summary['budget_utilization_pct']:.1f}%), "
                f"exceeding the budget by **₹{summary['over_budget_amount']:,.2f}**."
            )
        else:
            ans = (
                f"No, you are within your monthly budget of **₹{summary['monthly_budget']:,.2f}**. "
                f"You have spent **₹{summary['expenses']:,.2f}** ({summary['budget_utilization_pct']:.1f}%) "
                f"and have **₹{summary['remaining_budget']:,.2f}** remaining."
            )
        return {
            "answer": ans,
            "highlights": [
                f"Budget: ₹{summary['monthly_budget']:,.2f}",
                f"Spent: ₹{summary['expenses']:,.2f}",
                f"Remaining: ₹{summary['remaining_budget']:,.2f}",
            ],
            "metrics": summary,
        }

    # 4. How can I reduce my expenses?
    if any(k in q for k in ["reduce", "save", "cut", "optimize", "strategy", "strategies", "tip", "advice"]):
        cats = cat_data["categories"]
        if not cats:
            return {"answer": "No expenses to optimize yet for this month.", "highlights": [], "metrics": summary}
        top3 = cats[:3]
        total_potential = round(sum(c["amount"] * 0.15 for c in top3), 2)
        tips = [
            f"Trim **{c['name']}** (₹{c['amount']:,.2f}) by 15% to save **₹{c['amount'] * 0.15:,.2f}/mo**"
            for c in top3
        ]
        # Detect frequent small transactions
        freq_note = ""
        if not cur_exp_df.empty and len(cur_exp_df) >= 3:
            avg_tx = float(cur_exp_df["amount"].mean())
            freq_note = f" Your average transaction is ₹{avg_tx:,.2f} across {len(cur_exp_df)} expenses."
        ans = (
            f"Based on your {month_str} spending (₹{summary['expenses']:,.2f}), focusing on your top 3 categories "
            f"could save about **₹{total_potential:,.2f}/month**: " + "; ".join(tips) + "." + freq_note
        )
        return {
            "answer": ans,
            "highlights": [f"Potential monthly savings: ₹{total_potential:,.2f}"] + [
                f"{c['name']}: save ₹{c['amount'] * 0.15:,.2f}" for c in top3
            ],
            "metrics": summary,
        }

    # 5. Monthly financial summary (or default fallback)
    cats = cat_data["categories"]
    top_cat_str = f"{cats[0]['name']} (₹{cats[0]['amount']:,.2f})" if cats else "N/A"
    net_cashflow = summary["income"] - summary["expenses"]
    savings_rate = (net_cashflow / summary["income"] * 100.0) if summary["income"] > 0 else 0.0
    ans = (
        f"**Monthly Financial Summary ({month_str})**:\n"
        f"- **Income**: ₹{summary['income']:,.2f} ({summary['income_change_pct']:+.1f}% vs {prev_month_str})\n"
        f"- **Expenses**: ₹{summary['expenses']:,.2f} ({summary['expenses_change_pct']:+.1f}% vs {prev_month_str})\n"
        f"- **Net Cash Flow**: ₹{net_cashflow:,.2f} (Savings rate: {savings_rate:.1f}%)\n"
        f"- **Budget Utilization**: {summary['budget_utilization_pct']:.1f}% of ₹{summary['monthly_budget']:,.2f} "
        f"(₹{summary['remaining_budget']:,.2f} remaining)\n"
        f"- **Highest Spending Category**: {top_cat_str}"
    )
    return {
        "answer": ans,
        "highlights": [
            f"Income: ₹{summary['income']:,.2f}",
            f"Expenses: ₹{summary['expenses']:,.2f}",
            f"Net: ₹{net_cashflow:,.2f}",
            f"Top Category: {top_cat_str}",
        ],
        "metrics": summary,
    }
