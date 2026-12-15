import io
import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from models import db
from seed import seed_demo_data


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
    })
    with app.app_context():
        db.create_all()
        seed_demo_data(force=True)
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def test_health_and_ui_route(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"

    ui = client.get("/")
    assert ui.status_code == 200
    assert b"Expense Tracker" in ui.data


def test_dashboard_summary_and_sankey(client):
    summary = client.get("/api/dashboard/summary?month=2026-12").get_json()
    assert summary["income"] == 4200.0
    assert summary["expenses"] == 2356.0
    assert summary["monthly_budget"] == 2500.0

    sankey = client.get("/api/dashboard/sankey?month=2026-12").get_json()
    assert sankey["total_budget"] == 2500.0
    assert len(sankey["branches"]) >= 5
    names = {b["name"] for b in sankey["branches"]}
    assert "Food" in names
    assert "Groceries" in names


def test_expense_create_update_delete_updates_totals(client):
    cats = client.get("/api/categories").get_json()
    food_id = next(c["id"] for c in cats if c["name"] == "Food")

    # Create expense
    create_res = client.post("/api/expenses", json={
        "title": "Test Bistro",
        "amount": 200.0,
        "category_id": food_id,
        "date": "2026-12-12",
    })
    assert create_res.status_code == 201
    exp_id = create_res.get_json()["id"]

    # Verify summary & overspending alert updated
    summary = client.get("/api/dashboard/summary?month=2026-12").get_json()
    assert summary["expenses"] == 2556.0
    assert summary["is_over_budget"] is True
    assert summary["over_budget_amount"] == 56.0

    # Delete expense
    del_res = client.delete(f"/api/expenses/{exp_id}")
    assert del_res.status_code == 200
    summary_after = client.get("/api/dashboard/summary?month=2026-12").get_json()
    assert summary_after["expenses"] == 2356.0


def test_income_management(client):
    res = client.post("/api/income", json={
        "source": "Year-End Bonus",
        "amount": 800.0,
        "date": "2026-12-12",
    })
    assert res.status_code == 201
    summary = client.get("/api/dashboard/summary?month=2026-12").get_json()
    assert summary["income"] == 5000.0


def test_csv_upload_preview_and_confirm(client):
    csv_content = (
        "date,title,category,amount,notes\n"
        "2026-12-12,Health Clinic,Healthcare,120.00,Checkup\n"
        "bad-date,Broken Row,Food,-10,Invalid\n"
    )
    data = {"file": (io.BytesIO(csv_content.encode("utf-8")), "test.csv")}
    preview = client.post("/api/upload/preview", data=data, content_type="multipart/form-data")
    assert preview.status_code == 200
    pj = preview.get_json()
    assert pj["valid_count"] == 1
    assert pj["invalid_count"] == 1

    confirm = client.post("/api/upload/confirm", json={"rows": pj["valid_rows"]})
    assert confirm.status_code == 201
    cj = confirm.get_json()
    assert cj["inserted_count"] == 1
    assert "Healthcare" in cj["created_categories"]

    # New category appears in Sankey
    sankey = client.get("/api/dashboard/sankey?month=2026-12").get_json()
    assert any(b["name"] == "Healthcare" for b in sankey["branches"])


def test_budget_update_and_ai_advisor(client):
    b_res = client.post("/api/budgets", json={"category_id": "total", "month": "2026-12", "amount": 3000})
    assert b_res.status_code in (200, 201)

    sankey = client.get("/api/dashboard/sankey?month=2026-12").get_json()
    assert sankey["total_budget"] == 3000.0

    ai_res = client.post("/api/ai/ask", json={"month": "2026-12", "question": "Where am I spending the most?"})
    assert ai_res.status_code == 200
    assert "Miscellaneous" in ai_res.get_json()["answer"]


def test_calendar_and_reports_export(client):
    cal = client.get("/api/dashboard/calendar?month=2026-12").get_json()
    assert "2026-12-12" in cal["days"]

    csv_rep = client.get("/api/reports/export/csv?month=2026-12")
    assert csv_rep.status_code == 200
    assert b"Walmart" in csv_rep.data

    pdf_rep = client.get("/api/reports/export/pdf?month=2026-12")
    assert pdf_rep.status_code == 200
    assert pdf_rep.data.startswith(b"%PDF")


def test_bill_reminders_create_pay_delete(client):
    res = client.post("/api/bills", json={
        "title": "EB Bill",
        "bill_type": "Electricity",
        "amount": 1200.0,
        "due_date": "2026-12-18",
        "frequency": "Monthly",
    })
    assert res.status_code == 201
    bill_id = res.get_json()["id"]

    bills = client.get("/api/bills").get_json()
    assert any(b["title"] == "EB Bill" for b in bills)

    pay_res = client.post(f"/api/bills/{bill_id}/pay", json={"log_expense": True})
    assert pay_res.status_code == 200
    pay_json = pay_res.get_json()
    assert pay_json["bill"]["status"] == "paid"
    assert pay_json["next_bill"] is not None
    assert pay_json["next_bill"]["due_date"] == "2027-01-17"  # +30 days from 2026-12-18
    assert pay_json["next_bill"]["status"] == "pending"

    # Paying bill also logged expense (2356 + 1200 = 3556)
    summary = client.get("/api/dashboard/summary?month=2026-12").get_json()
    assert summary["expenses"] == 3556.0

    del_res = client.delete(f"/api/bills/{bill_id}")
    assert del_res.status_code == 200


def test_ai_advisor_goal_gap_and_bills(client):
    # Income=4200, Expenses=2356, Pending Bills=2548 -> Available=-704, Target=15000 -> Shortfall shown
    res = client.post("/api/ai/ask", json={
        "month": "2026-12",
        "question": "i need 15000 for next month ...what can do?",
    })
    assert res.status_code == 200
    ans = res.get_json()["answer"]
    assert "Goal Plan for ₹15,000.00" in ans
    assert "Shortfall Needed" in ans
    assert "Reduce" in ans

    bills_res = client.post("/api/ai/ask", json={
        "month": "2026-12",
        "question": "What bills are pending?",
    })
    assert bills_res.status_code == 200
    assert "EB Bill" in bills_res.get_json()["answer"]


def test_predictive_next_month_alerts(client):
    res = client.get("/api/predictive-alerts?month=2026-12")
    assert res.status_code == 200
    data = res.get_json()
    assert data["next_month"] == "2027-01"
    assert data["count"] >= 4
    assert data["total_predicted"] > 0
    titles = [p["title"] for p in data["predictions"]]
    assert any("Rent" in t for t in titles)
    assert any("Recharge" in t for t in titles)
    assert all(p["predicted_date"].startswith("2027-01-") for p in data["predictions"])

    ai_pred = client.post("/api/ai/ask", json={
        "month": "2026-12",
        "question": "Predict my next month expenses",
    })
    assert ai_pred.status_code == 200
    assert "Jan 2027" in ai_pred.get_json()["answer"]


def test_savings_create_list_delete(client):
    res = client.post("/api/savings", json={
        "title": "Monthly Cash Reserve",
        "savings_type": "Monthly Savings",
        "amount": 1000.0,
        "target_amount": 12000.0,
        "date": "2026-12-12",
        "frequency": "Monthly",
    })
    assert res.status_code == 201
    sav_id = res.get_json()["id"]

    list_res = client.get("/api/savings?month=2026-12").get_json()
    assert list_res["total_saved"] >= 1000.0
    assert any(i["title"] == "Monthly Cash Reserve" for i in list_res["items"])

    del_res = client.delete(f"/api/savings/{sav_id}")
    assert del_res.status_code == 200


def test_multi_user_register_login_isolation(client):
    # Register User 2 with initial salary 55000
    reg = client.post("/api/auth/register", json={
        "name": "Arjun Kumar",
        "email": "arjun@example.com",
        "password": "secret123",
        "monthly_salary": 55000.0,
        "monthly_limit": 45000.0,
        "month": "2026-12",
    })
    assert reg.status_code == 201
    u2_id = reg.get_json()["id"]
    assert u2_id != 1

    # Login as User 2
    login = client.post("/api/auth/login", json={
        "email": "arjun@example.com",
        "password": "secret123",
    })
    assert login.status_code == 200
    assert login.get_json()["id"] == u2_id

    # User 2 has 55000 income and 0 expenses (isolated from User 1)
    u2_sum = client.get("/api/dashboard/summary?month=2026-12", headers={"X-User-Id": str(u2_id)}).get_json()
    assert u2_sum["income"] == 55000.0
    assert u2_sum["expenses"] == 0.0

    # User 1 data remains untouched
    u1_sum = client.get("/api/dashboard/summary?month=2026-12", headers={"X-User-Id": "1"}).get_json()
    assert u1_sum["income"] == 4200.0
    assert u1_sum["expenses"] == 2356.0


def test_isolated_future_month_planner(client):
    # Pre-plan expenses for Jan 2027
    for title, cat, amt in [
        ("House Rent", "House Rent", 6500.0),
        ("Electricity Bill", "Electricity Bill", 1200.0),
        ("Food & Dining", "Food", 3000.0),
    ]:
        r = client.post("/api/planned-expenses", json={
            "month": "2027-01",
            "title": title,
            "category_name": cat,
            "amount": amt,
        })
        assert r.status_code == 201

    plan = client.get("/api/planned-expenses?month=2027-01").get_json()
    assert plan["total_planned"] == 10700.0
    assert plan["count"] == 3
    assert plan["top_item"]["title"] == "House Rent"

    # Must NOT mix with actual expenses or dashboard
    jan_sum = client.get("/api/dashboard/summary?month=2027-01").get_json()
    assert jan_sum["expenses"] == 0.0
    dec_sum = client.get("/api/dashboard/summary?month=2026-12").get_json()
    assert dec_sum["expenses"] == 2356.0


def test_family_members_and_shared_expenses(client):
    # Add family members: Priya via direct initial_spent + contribution
    r1 = client.post("/api/family-members", json={
        "name": "Priya",
        "relation": "Spouse",
        "initial_spent": 5000.0,
        "monthly_contribution": 2000.0,
        "month": "2026-12",
    })
    assert r1.status_code == 201
    for name, rel in [("Karthik", "Child"), ("Lakshmi", "Parent")]:
        r = client.post("/api/family-members", json={"name": name, "relation": rel})
        assert r.status_code == 201

    fam = client.get("/api/family-members?month=2026-12").get_json()
    assert fam["total_members"] == 4
    assert fam["total_family_spent"] == 7356.0  # 2356 + 5000
    assert fam["total_from_owner"] == 3000.0  # 5000 spent - 2000 contributed
    priya = next(m for m in fam["members"] if m["name"] == "Priya")
    assert priya["spent"] == 5000.0
    assert priya["from_owner"] == 3000.0

    # Scope toggle: family vs individual
    fam_sum = client.get("/api/dashboard/summary?month=2026-12&scope=family").get_json()
    assert fam_sum["expenses"] == 7356.0
    ind_sum = client.get("/api/dashboard/summary?month=2026-12&scope=individual").get_json()
    assert ind_sum["expenses"] == 2356.0


def test_ai_advisor_specific_category_and_merchant(client):
    food_res = client.post("/api/ai/ask", json={
        "month": "2026-12",
        "question": "what is my food expense this month",
    })
    assert food_res.status_code == 200
    ans = food_res.get_json()["answer"]
    assert "Food" in ans
    assert "₹350.00" in ans

    walmart_res = client.post("/api/ai/ask", json={
        "month": "2026-12",
        "question": "how much did I spend at walmart",
    })
    assert walmart_res.status_code == 200
    assert "Walmart" in walmart_res.get_json()["answer"]
    assert "₹95.80" in walmart_res.get_json()["answer"]


def test_ai_advisor_on_uploaded_preview_rows(client):
    preview_rows = [
        {"date": "2026-12-09", "title": "Swiggy Dinner", "category": "Food", "amount": 420.0},
        {"date": "2026-12-12", "title": "Zomato Lunch", "category": "Food", "amount": 540.0},
        {"date": "2026-12-08", "title": "BigBasket", "category": "Groceries", "amount": 1650.0},
    ]
    res = client.post("/api/ai/ask", json={
        "month": "2026-12",
        "question": "How much did I spend on Food in this file?",
        "preview_rows": preview_rows,
    })
    assert res.status_code == 200
    ans = res.get_json()["answer"]
    assert "Food" in ans
    assert "960" in ans or "960.00" in ans
