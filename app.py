from datetime import date, datetime, timedelta, timezone
from flask import Flask, jsonify, render_template, request, send_file
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import io
import os

from config import Config
from models import db, User, Category, Expense, Income, Budget, BillReminder, Savings, PlannedExpense, FamilyMember
from seed import seed_demo_data, DEFAULT_CATEGORIES
from services.analytics import (
    get_dashboard_summary,
    get_sankey_data,
    get_spending_trend,
    get_category_analysis,
    get_weekly_statistics,
    get_calendar_activity,
)
from services.ai_advisor import get_ai_insights_card, answer_advisor_question, answer_uploaded_rows_question
from services.upload_service import parse_uploaded_file, import_valid_expenses
from services.report_service import build_report_data, export_report_csv, export_report_pdf
from services.predictive_service import get_predictive_alerts


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    CORS(app)
    db.init_app(app)

    with app.app_context():
        db.create_all()
        # Safe migration for existing SQLite/MySQL DBs missing expenses.member_name
        try:
            cols = [c["name"] for c in db.inspect(db.engine).get_columns("expenses")]
            if "member_name" not in cols:
                db.session.execute(db.text("ALTER TABLE expenses ADD COLUMN member_name VARCHAR(100)"))
                db.session.commit()
        except Exception:
            db.session.rollback()
        if not app.config.get("TESTING"):
            seed_demo_data()

    def get_active_user() -> User:
        user_id = request.args.get("user_id", type=int) or request.headers.get("X-User-Id", type=int)
        if user_id:
            u = User.query.get(user_id)
            if u:
                return u
        u = User.query.first()
        if not u:
            u = seed_demo_data()
        return u

    def default_month() -> str:
        return request.args.get("month") or "2026-12"

    # ---------------- UI Route ----------------
    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/sample_expenses.csv")
    def download_sample_csv():
        csv_path = os.path.join(app.root_path, "sample_expenses.csv")
        return send_file(csv_path, mimetype="text/csv", as_attachment=True, download_name="sample_expenses.csv")

    @app.route("/api/health")
    def health():
        return jsonify({"status": "ok", "database": str(db.engine.url.drivername)})

    # ---------------- User Management ----------------
    @app.route("/api/users/current", methods=["GET"])
    def get_current_user():
        u = get_active_user()
        return jsonify(u.to_dict())

    @app.route("/api/users/current", methods=["PUT"])
    def update_current_user():
        u = get_active_user()
        data = request.get_json(silent=True) or {}
        if "name" in data and str(data["name"]).strip():
            u.name = str(data["name"]).strip()[:100]
        if "monthly_limit" in data:
            limit_val = float(data["monthly_limit"])
            if limit_val <= 0:
                return jsonify({"error": "Monthly limit must be greater than 0"}), 400
            u.monthly_limit = limit_val
        db.session.commit()
        return jsonify(u.to_dict())

    @app.route("/api/users", methods=["GET", "POST"])
    def users_collection():
        if request.method == "GET":
            return jsonify([u.to_dict() for u in User.query.all()])
        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        if not name or not email:
            return jsonify({"error": "Name and email are required"}), 400
        if User.query.filter_by(email=email).first():
            return jsonify({"error": "Email already registered"}), 409
        u = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(data.get("password", "user1234")),
            monthly_limit=float(data.get("monthly_limit", 40000.0)),
        )
        db.session.add(u)
        db.session.flush()
        for cname, ccolor, cicon in DEFAULT_CATEGORIES:
            db.session.add(Category(user_id=u.id, name=cname, color=ccolor, icon=cicon))
        db.session.commit()
        return jsonify(u.to_dict()), 201

    @app.route("/api/auth/register", methods=["POST"])
    def auth_register():
        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", "")).strip()
        monthly_salary = float(data.get("monthly_salary") or 0)
        monthly_limit = float(data.get("monthly_limit") or max(monthly_salary, 40000.0))
        month = str(data.get("month") or "2026-12").strip()

        if not name or not email or not password:
            return jsonify({"error": "Name, email, and password are required"}), 400
        if User.query.filter_by(email=email).first():
            return jsonify({"error": "An account with this email already exists"}), 409

        u = User(
            name=name[:100],
            email=email[:150],
            password_hash=generate_password_hash(password),
            monthly_limit=round(monthly_limit, 2),
        )
        db.session.add(u)
        db.session.flush()

        for cname, ccolor, cicon in DEFAULT_CATEGORIES:
            db.session.add(Category(user_id=u.id, name=cname, color=ccolor, icon=cicon))

        if monthly_salary > 0:
            sal_dt = datetime.strptime(f"{month}-01", "%Y-%m-%d").date()
            db.session.add(
                Income(
                    user_id=u.id,
                    source="Salary",
                    amount=round(monthly_salary, 2),
                    income_date=sal_dt,
                    notes="Initial monthly salary",
                )
            )
            db.session.add(
                Budget(
                    user_id=u.id,
                    category_id=None,
                    month=month,
                    amount=round(monthly_limit, 2),
                )
            )

        db.session.commit()
        return jsonify(u.to_dict()), 201

    @app.route("/api/auth/login", methods=["POST"])
    def auth_login():
        data = request.get_json(silent=True) or {}
        identifier = str(data.get("email") or data.get("identifier") or "").strip().lower()
        password = str(data.get("password", "")).strip()
        if not identifier or not password:
            return jsonify({"error": "Email/Name and password are required"}), 400

        u = User.query.filter(
            (db.func.lower(User.email) == identifier) | (db.func.lower(User.name) == identifier)
        ).first()
        if not u or not check_password_hash(u.password_hash, password):
            return jsonify({"error": "Invalid email or password"}), 401
        return jsonify(u.to_dict())

    # ---------------- Categories ----------------
    @app.route("/api/categories", methods=["GET", "POST"])
    def categories_collection():
        u = get_active_user()
        if request.method == "GET":
            cats = Category.query.filter_by(user_id=u.id).order_by(Category.name).all()
            return jsonify([c.to_dict() for c in cats])

        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        color = str(data.get("color", "#8b5cf6")).strip() or "#8b5cf6"
        icon = str(data.get("icon", "tag")).strip() or "tag"
        if not name:
            return jsonify({"error": "Category name is required"}), 400
        existing = Category.query.filter(
            Category.user_id == u.id, db.func.lower(Category.name) == name.lower()
        ).first()
        if existing:
            return jsonify({"error": f"Category '{name}' already exists"}), 409

        cat = Category(user_id=u.id, name=name[:80], color=color[:20], icon=icon[:50])
        db.session.add(cat)
        db.session.commit()
        return jsonify(cat.to_dict()), 201

    @app.route("/api/categories/<int:cat_id>", methods=["PUT", "DELETE"])
    def category_item(cat_id):
        u = get_active_user()
        cat = Category.query.filter_by(id=cat_id, user_id=u.id).first_or_404()
        if request.method == "PUT":
            data = request.get_json(silent=True) or {}
            if "name" in data and str(data["name"]).strip():
                cat.name = str(data["name"]).strip()[:80]
            if "color" in data and str(data["color"]).strip():
                cat.color = str(data["color"]).strip()[:20]
            if "icon" in data and str(data["icon"]).strip():
                cat.icon = str(data["icon"]).strip()[:50]
            db.session.commit()
            return jsonify(cat.to_dict())

        linked = Expense.query.filter_by(category_id=cat.id).count()
        if linked > 0:
            return jsonify({"error": f"Cannot delete category with {linked} existing expenses"}), 400
        db.session.delete(cat)
        db.session.commit()
        return jsonify({"deleted": True, "id": cat_id})

    # ---------------- Expenses ----------------
    @app.route("/api/expenses", methods=["GET", "POST"])
    def expenses_collection():
        u = get_active_user()
        if request.method == "GET":
            q = Expense.query.filter_by(user_id=u.id)
            month = request.args.get("month")
            if month:
                start_dt = datetime.strptime(f"{month}-01", "%Y-%m-%d").date()
                year, m = map(int, month.split("-"))
                next_m = datetime(year + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1).date()
                q = q.filter(Expense.expense_date >= start_dt, Expense.expense_date < next_m)
            cat_id = request.args.get("category_id", type=int)
            if cat_id:
                q = q.filter(Expense.category_id == cat_id)
            dt_str = request.args.get("date")
            if dt_str:
                q = q.filter(Expense.expense_date == datetime.strptime(dt_str, "%Y-%m-%d").date())
            search = (request.args.get("search") or "").strip().lower()
            rows = q.order_by(Expense.expense_date.desc(), Expense.id.desc()).all()
            if search:
                rows = [r for r in rows if search in r.title.lower() or (r.category and search in r.category.name.lower())]
            return jsonify([r.to_dict() for r in rows])

        data = request.get_json(silent=True) or {}
        try:
            title = str(data.get("title", "")).strip()
            amount = float(data.get("amount", 0))
            dt_str = data.get("expense_date") or data.get("date")
            exp_date = datetime.strptime(dt_str, "%Y-%m-%d").date()
            cat_id = data.get("category_id")
            cat_name = str(data.get("category", "")).strip()
            if not title or amount <= 0:
                return jsonify({"error": "Valid title and positive amount are required"}), 400

            if cat_id:
                cat = Category.query.filter_by(id=int(cat_id), user_id=u.id).first()
                if not cat:
                    return jsonify({"error": "Category not found"}), 404
            elif cat_name:
                cat = Category.query.filter(
                    Category.user_id == u.id, db.func.lower(Category.name) == cat_name.lower()
                ).first()
                if not cat:
                    cat = Category(user_id=u.id, name=cat_name[:80], color="#8b5cf6", icon="tag")
                    db.session.add(cat)
                    db.session.flush()
            else:
                return jsonify({"error": "Category is required"}), 400

            exp = Expense(
                user_id=u.id,
                category_id=cat.id,
                title=title[:150],
                amount=round(amount, 2),
                expense_date=exp_date,
                member_name=str(data.get("member_name", "")).strip()[:100] or None,
                notes=str(data.get("notes", "")),
            )
            db.session.add(exp)
            db.session.commit()
            return jsonify(exp.to_dict()), 201
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/expenses/<int:exp_id>", methods=["PUT", "DELETE"])
    def expense_item(exp_id):
        u = get_active_user()
        exp = Expense.query.filter_by(id=exp_id, user_id=u.id).first_or_404()
        if request.method == "DELETE":
            db.session.delete(exp)
            db.session.commit()
            return jsonify({"deleted": True, "id": exp_id})

        data = request.get_json(silent=True) or {}
        try:
            if "title" in data and str(data["title"]).strip():
                exp.title = str(data["title"]).strip()[:150]
            if "amount" in data:
                amt = float(data["amount"])
                if amt <= 0:
                    return jsonify({"error": "Amount must be greater than 0"}), 400
                exp.amount = round(amt, 2)
            if "expense_date" in data or "date" in data:
                dt_str = data.get("expense_date") or data.get("date")
                exp.expense_date = datetime.strptime(dt_str, "%Y-%m-%d").date()
            if "category_id" in data:
                cat = Category.query.filter_by(id=int(data["category_id"]), user_id=u.id).first()
                if not cat:
                    return jsonify({"error": "Category not found"}), 404
                exp.category_id = cat.id
            if "member_name" in data:
                exp.member_name = str(data["member_name"] or "").strip()[:100] or None
            if "notes" in data:
                exp.notes = str(data["notes"])
            db.session.commit()
            return jsonify(exp.to_dict())
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    # ---------------- Income ----------------
    @app.route("/api/income", methods=["GET", "POST"])
    def income_collection():
        u = get_active_user()
        if request.method == "GET":
            rows = Income.query.filter_by(user_id=u.id).order_by(Income.income_date.desc(), Income.id.desc()).all()
            return jsonify([r.to_dict() for r in rows])

        data = request.get_json(silent=True) or {}
        try:
            source = str(data.get("source") or data.get("title") or "").strip()
            amount = float(data.get("amount", 0))
            dt_str = data.get("income_date") or data.get("date")
            inc_date = datetime.strptime(dt_str, "%Y-%m-%d").date()
            if not source or amount <= 0:
                return jsonify({"error": "Valid source and positive amount are required"}), 400
            inc = Income(
                user_id=u.id,
                source=source[:150],
                amount=round(amount, 2),
                income_date=inc_date,
                notes=str(data.get("notes", "")),
            )
            db.session.add(inc)
            db.session.commit()
            return jsonify(inc.to_dict()), 201
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/income/<int:inc_id>", methods=["PUT", "DELETE"])
    def income_item(inc_id):
        u = get_active_user()
        inc = Income.query.filter_by(id=inc_id, user_id=u.id).first_or_404()
        if request.method == "DELETE":
            db.session.delete(inc)
            db.session.commit()
            return jsonify({"deleted": True, "id": inc_id})

        data = request.get_json(silent=True) or {}
        try:
            if "source" in data or "title" in data:
                inc.source = str(data.get("source") or data.get("title")).strip()[:150]
            if "amount" in data:
                amt = float(data["amount"])
                if amt <= 0:
                    return jsonify({"error": "Amount must be greater than 0"}), 400
                inc.amount = round(amt, 2)
            if "income_date" in data or "date" in data:
                dt_str = data.get("income_date") or data.get("date")
                inc.income_date = datetime.strptime(dt_str, "%Y-%m-%d").date()
            if "notes" in data:
                inc.notes = str(data["notes"])
            db.session.commit()
            return jsonify(inc.to_dict())
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    # ---------------- Combined Transactions ----------------
    @app.route("/api/transactions", methods=["GET"])
    def transactions_list():
        u = get_active_user()
        month = request.args.get("month")
        dt_str = request.args.get("date")
        tx_type = request.args.get("type", "all").lower()
        cat_id = request.args.get("category_id", type=int)
        search = (request.args.get("search") or "").strip().lower()
        limit = request.args.get("limit", type=int)
        scope = request.args.get("scope", "family")

        items = []
        if tx_type in ("all", "expense"):
            eq = Expense.query.filter_by(user_id=u.id)
            if cat_id:
                eq = eq.filter(Expense.category_id == cat_id)
            if dt_str:
                eq = eq.filter(Expense.expense_date == datetime.strptime(dt_str, "%Y-%m-%d").date())
            for e in eq.all():
                if scope == "individual":
                    mn = (e.member_name or "").strip().lower()
                    if mn and mn != u.name.strip().lower():
                        continue
                d = e.to_dict()
                d["date"] = d["expense_date"]
                items.append(d)

        if tx_type in ("all", "income") and not cat_id:
            iq = Income.query.filter_by(user_id=u.id)
            if dt_str:
                iq = iq.filter(Income.income_date == datetime.strptime(dt_str, "%Y-%m-%d").date())
            for inc in iq.all():
                items.append(inc.to_dict())

        if month and not dt_str:
            items = [x for x in items if x["date"].startswith(month)]
        if search:
            items = [
                x for x in items
                if search in x["title"].lower() or search in x["category_name"].lower()
            ]

        items.sort(key=lambda x: (x["date"], x["id"]), reverse=True)
        if limit:
            items = items[:limit]
        return jsonify(items)

    # ---------------- Budgets ----------------
    @app.route("/api/budgets", methods=["GET", "POST"])
    def budgets_collection():
        u = get_active_user()
        if request.method == "GET":
            month = default_month()
            budgets = Budget.query.filter_by(user_id=u.id, month=month).all()
            cat_data = get_category_analysis(u.id, month, period="month")
            spent_map = {c["category_id"]: c["amount"] for c in cat_data["categories"]}
            total_spent = cat_data["total_spent"]

            result = []
            for b in budgets:
                d = b.to_dict()
                spent = total_spent if b.category_id is None else spent_map.get(b.category_id, 0.0)
                d["spent"] = round(spent, 2)
                d["remaining"] = round(d["amount"] - spent, 2)
                d["utilization_pct"] = round((spent / d["amount"]) * 100.0, 1) if d["amount"] > 0 else 0.0
                d["over_budget"] = spent > d["amount"]
                result.append(d)
            return jsonify(result)

        data = request.get_json(silent=True) or {}
        month = str(data.get("month") or default_month()).strip()
        cat_id = data.get("category_id")
        if cat_id in ("", None, "total"):
            cat_id = None
        else:
            cat_id = int(cat_id)
        try:
            amount = float(data.get("amount", 0))
            if amount <= 0:
                return jsonify({"error": "Budget amount must be greater than 0"}), 400
        except Exception:
            return jsonify({"error": "Invalid budget amount"}), 400

        existing = Budget.query.filter_by(user_id=u.id, category_id=cat_id, month=month).first()
        if existing:
            existing.amount = round(amount, 2)
            db.session.commit()
            return jsonify(existing.to_dict())

        b = Budget(user_id=u.id, category_id=cat_id, month=month, amount=round(amount, 2))
        db.session.add(b)
        db.session.commit()
        return jsonify(b.to_dict()), 201

    @app.route("/api/budgets/<int:budget_id>", methods=["PUT", "DELETE"])
    def budget_item(budget_id):
        u = get_active_user()
        b = Budget.query.filter_by(id=budget_id, user_id=u.id).first_or_404()
        if request.method == "DELETE":
            db.session.delete(b)
            db.session.commit()
            return jsonify({"deleted": True, "id": budget_id})

        data = request.get_json(silent=True) or {}
        amt = float(data.get("amount", 0))
        if amt <= 0:
            return jsonify({"error": "Budget amount must be greater than 0"}), 400
        b.amount = round(amt, 2)
        db.session.commit()
        return jsonify(b.to_dict())

    # ---------------- Dashboard Analytics & Sankey ----------------
    @app.route("/api/dashboard/summary")
    def dashboard_summary():
        u = get_active_user()
        scope = request.args.get("scope", "family")
        return jsonify(get_dashboard_summary(u.id, default_month(), scope=scope))

    @app.route("/api/dashboard/sankey")
    def dashboard_sankey():
        u = get_active_user()
        period = request.args.get("period", "month")
        scope = request.args.get("scope", "family")
        return jsonify(get_sankey_data(u.id, default_month(), period=period, scope=scope))

    @app.route("/api/dashboard/trend")
    def dashboard_trend():
        u = get_active_user()
        period = request.args.get("period", "week")
        scope = request.args.get("scope", "family")
        return jsonify(get_spending_trend(u.id, default_month(), period=period, scope=scope))

    @app.route("/api/dashboard/categories")
    def dashboard_categories():
        u = get_active_user()
        period = request.args.get("period", "month")
        scope = request.args.get("scope", "family")
        return jsonify(get_category_analysis(u.id, default_month(), period=period, scope=scope))

    @app.route("/api/dashboard/statistics")
    def dashboard_statistics():
        u = get_active_user()
        scope = request.args.get("scope", "family")
        return jsonify(get_weekly_statistics(u.id, default_month(), scope=scope))

    @app.route("/api/dashboard/calendar")
    def dashboard_calendar():
        u = get_active_user()
        scope = request.args.get("scope", "family")
        return jsonify(get_calendar_activity(u.id, default_month(), scope=scope))

    # ---------------- CSV / Excel Upload ----------------
    @app.route("/api/upload/preview", methods=["POST"])
    def upload_preview():
        if "file" not in request.files:
            return jsonify({"error": "No file part in request"}), 400
        file = request.files["file"]
        if not file.filename:
            return jsonify({"error": "No file selected"}), 400
        try:
            result = parse_uploaded_file(file)
            return jsonify(result)
        except Exception as exc:
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/upload/confirm", methods=["POST"])
    def upload_confirm():
        u = get_active_user()
        data = request.get_json(silent=True) or {}
        rows = data.get("rows", [])
        if not rows:
            return jsonify({"error": "No valid rows provided to import"}), 400
        result = import_valid_expenses(u.id, rows)
        return jsonify(result), 201

    # ---------------- AI Budget Advisor ----------------
    @app.route("/api/ai/insights")
    def ai_insights():
        u = get_active_user()
        return jsonify(get_ai_insights_card(u.id, default_month()))

    @app.route("/api/ai/ask", methods=["POST"])
    def ai_ask():
        u = get_active_user()
        data = request.get_json(silent=True) or {}
        question = str(data.get("question", "")).strip()
        month = str(data.get("month") or default_month())
        preview_rows = data.get("preview_rows")
        if not question:
            return jsonify({"error": "Question is required"}), 400
        if isinstance(preview_rows, list) and len(preview_rows) > 0:
            return jsonify(answer_uploaded_rows_question(preview_rows, question))
        return jsonify(answer_advisor_question(u.id, month, question))

    # ---------------- Bill Reminders ----------------
    @app.route("/api/bills", methods=["GET", "POST"])
    def bills_collection():
        u = get_active_user()
        if request.method == "GET":
            ref_str = request.args.get("ref_date")
            ref_dt = datetime.strptime(ref_str, "%Y-%m-%d").date() if ref_str else date.today()
            bills = BillReminder.query.filter_by(user_id=u.id).order_by(
                BillReminder.status.asc(), BillReminder.due_date.asc()
            ).all()
            return jsonify([b.to_dict(ref_date=ref_dt) for b in bills])

        data = request.get_json(silent=True) or {}
        try:
            title = str(data.get("title", "")).strip()
            amount = float(data.get("amount", 0))
            due_dt = datetime.strptime(data.get("due_date"), "%Y-%m-%d").date()
            if not title or amount <= 0:
                return jsonify({"error": "Valid bill title and positive amount are required"}), 400
            bill = BillReminder(
                user_id=u.id,
                title=title[:150],
                bill_type=str(data.get("bill_type") or "Other").strip()[:60],
                amount=round(amount, 2),
                due_date=due_dt,
                frequency=str(data.get("frequency") or "Monthly").strip()[:30],
                status="pending",
                notes=str(data.get("notes", "")),
            )
            db.session.add(bill)
            db.session.commit()
            return jsonify(bill.to_dict(ref_date=date.today())), 201
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/bills/<int:bill_id>/pay", methods=["POST"])
    def pay_bill(bill_id):
        u = get_active_user()
        bill = BillReminder.query.filter_by(id=bill_id, user_id=u.id).first_or_404()
        data = request.get_json(silent=True) or {}
        log_expense = data.get("log_expense", True)
        paid_date_str = data.get("paid_date")
        exp_date = (
            datetime.strptime(paid_date_str, "%Y-%m-%d").date()
            if paid_date_str
            else bill.due_date
        )

        bill.status = "paid"
        bill.paid_at = datetime.now(timezone.utc)

        next_bill = None
        freq = (bill.frequency or "Monthly").lower()
        if freq in ("monthly", "quarterly"):
            delta_days = 90 if freq == "quarterly" else 30
            next_due = bill.due_date + timedelta(days=delta_days)
            already_exists = BillReminder.query.filter_by(
                user_id=u.id, title=bill.title, due_date=next_due
            ).first()
            if not already_exists:
                next_bill = BillReminder(
                    user_id=u.id,
                    title=bill.title,
                    bill_type=bill.bill_type,
                    amount=bill.amount,
                    due_date=next_due,
                    frequency=bill.frequency,
                    status="pending",
                    notes=bill.notes,
                )
                db.session.add(next_bill)

        if log_expense:
            cat = Category.query.filter(
                Category.user_id == u.id,
                db.func.lower(Category.name).in_(["utilities", "other"]),
            ).order_by(Category.name.desc()).first()
            if not cat:
                cat = Category(user_id=u.id, name="Utilities", color="#14b8a6", icon="zap")
                db.session.add(cat)
                db.session.flush()
            db.session.add(
                Expense(
                    user_id=u.id,
                    category_id=cat.id,
                    title=bill.title,
                    amount=bill.amount,
                    expense_date=exp_date,
                    notes=f"Paid bill ({bill.bill_type})",
                )
            )

        db.session.commit()
        ref_dt = date.today()
        return jsonify({
            "bill": bill.to_dict(ref_date=ref_dt),
            "next_bill": next_bill.to_dict(ref_date=ref_dt) if next_bill else None,
            "logged_expense": bool(log_expense),
        })

    @app.route("/api/bills/<int:bill_id>", methods=["PUT", "DELETE"])
    def bill_item(bill_id):
        u = get_active_user()
        bill = BillReminder.query.filter_by(id=bill_id, user_id=u.id).first_or_404()
        if request.method == "DELETE":
            db.session.delete(bill)
            db.session.commit()
            return jsonify({"deleted": True, "id": bill_id})

        data = request.get_json(silent=True) or {}
        try:
            if "title" in data and str(data["title"]).strip():
                bill.title = str(data["title"]).strip()[:150]
            if "bill_type" in data:
                bill.bill_type = str(data["bill_type"]).strip()[:60]
            if "amount" in data:
                amt = float(data["amount"])
                if amt <= 0:
                    return jsonify({"error": "Amount must be greater than 0"}), 400
                bill.amount = round(amt, 2)
            if "due_date" in data:
                bill.due_date = datetime.strptime(data["due_date"], "%Y-%m-%d").date()
            if "frequency" in data:
                bill.frequency = str(data["frequency"]).strip()[:30]
            if "status" in data:
                bill.status = str(data["status"]).strip()[:20]
            if "notes" in data:
                bill.notes = str(data["notes"])
            db.session.commit()
            return jsonify(bill.to_dict(ref_date=date.today()))
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/predictive-alerts", methods=["GET"])
    def predictive_alerts():
        u = get_active_user()
        return jsonify(get_predictive_alerts(u.id, default_month()))

    # ---------------- Savings ----------------
    @app.route("/api/savings", methods=["GET", "POST"])
    def savings_collection():
        u = get_active_user()
        if request.method == "GET":
            month = request.args.get("month")
            rows = Savings.query.filter_by(user_id=u.id).order_by(
                Savings.savings_date.desc(), Savings.id.desc()
            ).all()
            items = [r.to_dict() for r in rows]
            total_saved = round(sum(i["amount"] for i in items), 2)
            month_saved = round(
                sum(i["amount"] for i in items if not month or i["savings_date"].startswith(month)), 2
            )
            by_type = {}
            for i in items:
                by_type[i["savings_type"]] = round(by_type.get(i["savings_type"], 0.0) + i["amount"], 2)
            top_type = max(by_type.items(), key=lambda x: x[1])[0] if by_type else "None"
            return jsonify({
                "items": items,
                "total_saved": total_saved,
                "month_saved": month_saved,
                "by_type": by_type,
                "top_type": top_type,
            })

        data = request.get_json(silent=True) or {}
        try:
            title = str(data.get("title", "")).strip()
            amount = float(data.get("amount", 0))
            dt_str = data.get("savings_date") or data.get("date")
            sav_dt = datetime.strptime(dt_str, "%Y-%m-%d").date()
            target_raw = data.get("target_amount")
            target_amt = float(target_raw) if target_raw not in (None, "", 0, "0") else None
            if not title or amount <= 0:
                return jsonify({"error": "Valid savings title and positive amount are required"}), 400
            item = Savings(
                user_id=u.id,
                title=title[:150],
                savings_type=str(data.get("savings_type") or "Monthly Savings").strip()[:60],
                amount=round(amount, 2),
                target_amount=round(target_amt, 2) if target_amt else None,
                savings_date=sav_dt,
                frequency=str(data.get("frequency") or "Monthly").strip()[:30],
                notes=str(data.get("notes", "")),
            )
            db.session.add(item)
            db.session.commit()
            return jsonify(item.to_dict()), 201
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/savings/<int:sav_id>", methods=["PUT", "DELETE"])
    def savings_item(sav_id):
        u = get_active_user()
        item = Savings.query.filter_by(id=sav_id, user_id=u.id).first_or_404()
        if request.method == "DELETE":
            db.session.delete(item)
            db.session.commit()
            return jsonify({"deleted": True, "id": sav_id})

        data = request.get_json(silent=True) or {}
        try:
            if "title" in data and str(data["title"]).strip():
                item.title = str(data["title"]).strip()[:150]
            if "savings_type" in data:
                item.savings_type = str(data["savings_type"]).strip()[:60]
            if "amount" in data:
                amt = float(data["amount"])
                if amt <= 0:
                    return jsonify({"error": "Amount must be greater than 0"}), 400
                item.amount = round(amt, 2)
            if "target_amount" in data:
                t = data["target_amount"]
                item.target_amount = round(float(t), 2) if t not in (None, "", 0, "0") else None
            if "savings_date" in data or "date" in data:
                dt_str = data.get("savings_date") or data.get("date")
                item.savings_date = datetime.strptime(dt_str, "%Y-%m-%d").date()
            if "frequency" in data:
                item.frequency = str(data["frequency"]).strip()[:30]
            if "notes" in data:
                item.notes = str(data["notes"])
            db.session.commit()
            return jsonify(item.to_dict())
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    # ---------------- Isolated Future Month Budget Planner ----------------
    @app.route("/api/planned-expenses", methods=["GET", "POST"])
    def planned_expenses_collection():
        u = get_active_user()
        if request.method == "GET":
            month = request.args.get("month") or "2027-01"
            rows = PlannedExpense.query.filter_by(user_id=u.id, month=month).order_by(
                PlannedExpense.id.desc()
            ).all()
            items = [r.to_dict() for r in rows]
            total_planned = round(sum(i["amount"] for i in items), 2)
            by_cat = {}
            for i in items:
                by_cat[i["category_name"]] = round(by_cat.get(i["category_name"], 0.0) + i["amount"], 2)
            top_item = max(items, key=lambda x: x["amount"]) if items else None
            return jsonify({
                "month": month,
                "total_planned": total_planned,
                "count": len(items),
                "by_category": by_cat,
                "top_item": top_item,
                "items": items,
            })

        data = request.get_json(silent=True) or {}
        try:
            month = str(data.get("month") or "2027-01").strip()
            title = str(data.get("title", "")).strip()
            category_name = str(data.get("category_name") or "Other").strip()
            amount = float(data.get("amount", 0))
            if not title or amount <= 0:
                return jsonify({"error": "Valid expense title and positive amount are required"}), 400
            item = PlannedExpense(
                user_id=u.id,
                month=month[:7],
                title=title[:150],
                category_name=category_name[:80],
                amount=round(amount, 2),
                notes=str(data.get("notes", "")),
            )
            db.session.add(item)
            db.session.commit()
            return jsonify(item.to_dict()), 201
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    @app.route("/api/planned-expenses/<int:plan_id>", methods=["PUT", "DELETE"])
    def planned_expense_item(plan_id):
        u = get_active_user()
        item = PlannedExpense.query.filter_by(id=plan_id, user_id=u.id).first_or_404()
        if request.method == "DELETE":
            db.session.delete(item)
            db.session.commit()
            return jsonify({"deleted": True, "id": plan_id})

        data = request.get_json(silent=True) or {}
        try:
            if "title" in data and str(data["title"]).strip():
                item.title = str(data["title"]).strip()[:150]
            if "category_name" in data:
                item.category_name = str(data["category_name"]).strip()[:80]
            if "amount" in data:
                amt = float(data["amount"])
                if amt <= 0:
                    return jsonify({"error": "Amount must be greater than 0"}), 400
                item.amount = round(amt, 2)
            if "notes" in data:
                item.notes = str(data["notes"])
            db.session.commit()
            return jsonify(item.to_dict())
        except Exception as exc:
            db.session.rollback()
            return jsonify({"error": str(exc)}), 400

    # ---------------- Family Members ----------------
    @app.route("/api/family-members", methods=["GET", "POST"])
    def family_members_collection():
        u = get_active_user()
        if request.method == "GET":
            month = request.args.get("month") or default_month()
            members = FamilyMember.query.filter_by(user_id=u.id).order_by(FamilyMember.id.asc()).all()

            # Compute per-member expenses for the selected month
            start_dt = datetime.strptime(f"{month}-01", "%Y-%m-%d").date()
            year, m = map(int, month.split("-"))
            next_m = datetime(year + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1).date()
            exps = Expense.query.filter(
                Expense.user_id == u.id,
                Expense.expense_date >= start_dt,
                Expense.expense_date < next_m,
            ).all()

            spent_map = {}
            total_family_spent = 0.0
            for e in exps:
                who = (e.member_name or "").strip() or u.name
                amt = float(e.amount)
                spent_map[who.lower()] = round(spent_map.get(who.lower(), 0.0) + amt, 2)
                total_family_spent = round(total_family_spent + amt, 2)

            primary_spent = spent_map.get(u.name.lower(), 0.0)
            roster = []
            total_from_owner = 0.0
            for mem in members:
                d = mem.to_dict()
                m_spent = spent_map.get(mem.name.lower(), 0.0)
                contrib = float(mem.monthly_contribution or 0.0)
                from_owner = round(max(0.0, m_spent - contrib), 2)
                total_from_owner = round(total_from_owner + from_owner, 2)
                d["spent"] = m_spent
                d["from_owner"] = from_owner
                d["share_pct"] = round((m_spent / total_family_spent) * 100.0, 1) if total_family_spent > 0 else 0.0
                d["is_owner"] = False
                roster.append(d)

            owner_row = {
                "id": None,
                "name": u.name,
                "relation": "Primary Owner",
                "monthly_contribution": primary_spent,
                "avatar_color": "#8b5cf6",
                "spent": primary_spent,
                "from_owner": round(primary_spent + total_from_owner, 2),
                "share_pct": round((primary_spent / total_family_spent) * 100.0, 1) if total_family_spent > 0 else 0.0,
                "is_owner": True,
            }
            roster.insert(0, owner_row)

            return jsonify({
                "month": month,
                "total_members": len(roster),
                "total_family_spent": total_family_spent,
                "total_from_owner": total_from_owner,
                "owner_effective_total": round(primary_spent + total_from_owner, 2),
                "members": roster,
            })

        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        relation = str(data.get("relation") or "Family").strip()
        contrib = float(data.get("monthly_contribution") or 0)
        initial_spent = float(data.get("initial_spent") or 0)
        month = str(data.get("month") or default_month()).strip()
        color = str(data.get("avatar_color") or "#06b6d4").strip()
        if not name:
            return jsonify({"error": "Member name is required"}), 400
        if name.lower() == u.name.lower() or FamilyMember.query.filter(
            FamilyMember.user_id == u.id, db.func.lower(FamilyMember.name) == name.lower()
        ).first():
            return jsonify({"error": f"'{name}' is already in your family list"}), 409

        mem = FamilyMember(
            user_id=u.id,
            name=name[:100],
            relation=relation[:60],
            monthly_contribution=round(contrib, 2),
            avatar_color=color[:20],
        )
        db.session.add(mem)
        db.session.flush()

        if initial_spent > 0:
            cat = Category.query.filter(
                Category.user_id == u.id,
                db.func.lower(Category.name).in_(["miscellaneous", "other"]),
            ).first() or Category.query.filter_by(user_id=u.id).first()
            if not cat:
                cat = Category(user_id=u.id, name="Other", color="#ec4899", icon="tag")
                db.session.add(cat)
                db.session.flush()
            exp_dt = datetime.strptime(f"{month}-12", "%Y-%m-%d").date()
            db.session.add(
                Expense(
                    user_id=u.id,
                    category_id=cat.id,
                    title=f"{mem.name} ({mem.relation}) Expenses",
                    amount=round(initial_spent, 2),
                    expense_date=exp_dt,
                    member_name=mem.name,
                    notes=f"Member initial spent (Contributed: ₹{contrib:,.2f})",
                )
            )

        db.session.commit()
        return jsonify(mem.to_dict()), 201

    @app.route("/api/family-members/<int:mem_id>", methods=["DELETE"])
    def family_member_item(mem_id):
        u = get_active_user()
        mem = FamilyMember.query.filter_by(id=mem_id, user_id=u.id).first_or_404()
        db.session.delete(mem)
        db.session.commit()
        return jsonify({"deleted": True, "id": mem_id})

    # ---------------- Reports & Exports ----------------
    @app.route("/api/reports")
    def reports_view():
        u = get_active_user()
        return jsonify(build_report_data(u.id, default_month()))

    @app.route("/api/reports/export/csv")
    def reports_export_csv():
        u = get_active_user()
        month = default_month()
        csv_bytes = export_report_csv(u.id, month)
        return send_file(
            io.BytesIO(csv_bytes),
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"expense_report_{month}.csv",
        )

    @app.route("/api/reports/export/pdf")
    def reports_export_pdf():
        u = get_active_user()
        month = default_month()
        pdf_bytes = export_report_pdf(u.id, month)
        return send_file(
            io.BytesIO(pdf_bytes),
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"expense_report_{month}.pdf",
        )

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=5000, debug=True)
