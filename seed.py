from datetime import date
from werkzeug.security import generate_password_hash
from models import db, User, Category, Expense, Income, Budget, BillReminder, Savings


DEFAULT_CATEGORIES = [
    ("Food", "#9333ea", "utensils"),
    ("Groceries", "#eab308", "shopping-cart"),
    ("Transport", "#06b6d4", "car"),
    ("Miscellaneous", "#3b82f6", "layers"),
    ("Other", "#ec4899", "tag"),
    ("Shopping", "#f97316", "shopping-bag"),
    ("Utilities", "#14b8a6", "zap"),
    ("Education", "#6366f1", "book-open"),
]


def seed_demo_data(force: bool = False) -> User:
    """Create initial demo user, categories, budgets, expenses, and income if empty."""
    existing = User.query.first()
    if existing and not force:
        return existing

    user = User(
        name="Nithish",
        email="nithish@expensetracker.local",
        password_hash=generate_password_hash("demo1234"),
        monthly_limit=4000.00,
    )
    db.session.add(user)
    db.session.flush()

    cat_map = {}
    for name, color, icon in DEFAULT_CATEGORIES:
        cat = Category(user_id=user.id, name=name, color=color, icon=icon)
        db.session.add(cat)
        db.session.flush()
        cat_map[name] = cat

    # Demo Monthly Total Budget (Dec 2026) & Category Budgets
    db.session.add(Budget(user_id=user.id, category_id=None, month="2026-12", amount=2500.00))
    db.session.add(Budget(user_id=user.id, category_id=cat_map["Food"].id, month="2026-12", amount=300.00))
    db.session.add(Budget(user_id=user.id, category_id=cat_map["Groceries"].id, month="2026-12", amount=650.00))
    db.session.add(Budget(user_id=user.id, category_id=cat_map["Transport"].id, month="2026-12", amount=300.00))
    db.session.add(Budget(user_id=user.id, category_id=cat_map["Miscellaneous"].id, month="2026-12", amount=700.00))
    db.session.add(Budget(user_id=user.id, category_id=cat_map["Other"].id, month="2026-12", amount=400.00))

    # Previous month budget (Nov 2026) for MoM comparison
    db.session.add(Budget(user_id=user.id, category_id=None, month="2026-11", amount=2500.00))

    # Demo Income (Nov + Dec 2026)
    demo_incomes = [
        ("Salary", 3200.00, date(2026, 12, 9), "Monthly primary salary (Demo)"),
        ("Freelance Design", 1000.00, date(2026, 12, 3), "UI consulting project (Demo)"),
        ("Salary", 3200.00, date(2026, 11, 9), "November salary (Demo)"),
        ("Dividends", 690.00, date(2026, 11, 20), "Portfolio dividend (Demo)"),
        ("Opening Balance Transfer", 5426.00, date(2026, 10, 28), "Prior savings balance (Demo)"),
    ]
    for source, amt, dt, notes in demo_incomes:
        db.session.add(Income(user_id=user.id, source=source, amount=amt, income_date=dt, notes=notes))

    # Demo Expenses (Dec 2026 + Nov 2026)
    demo_expenses = [
        # Dec 2026
        ("Walmart", "Food", 95.80, date(2026, 12, 12), "Snacks and dining"),
        ("Whole Foods", "Food", 142.20, date(2026, 12, 10), "Dinner & lunch"),
        ("Cafe Bistro", "Food", 112.00, date(2026, 12, 4), "Team lunch"),
        ("Costco Wholesale", "Groceries", 385.00, date(2026, 12, 8), "Monthly pantry"),
        ("Fresh Market", "Groceries", 215.00, date(2026, 12, 2), "Weekly groceries"),
        ("Gas Station", "Transport", 45.00, date(2026, 12, 11), "Fuel refill"),
        ("City Metro & Uber", "Transport", 205.00, date(2026, 12, 5), "Monthly transit pass & rides"),
        ("Home Depot & Tech", "Miscellaneous", 420.00, date(2026, 12, 7), "Home office equipment"),
        ("Amazon Prime", "Miscellaneous", 230.00, date(2026, 12, 3), "Accessories"),
        ("Medical & Misc", "Other", 190.00, date(2026, 12, 6), "Pharmacy & wellness"),
        ("Streaming & Subscriptions", "Other", 160.00, date(2026, 12, 1), "Monthly subscriptions"),
        ("Winter Jacket", "Shopping", 156.00, date(2026, 12, 9), "Apparel"),
        # Nov 2026 (realistic MoM comparison with small deviations)
        ("Trader Joe's", "Food", 325.00, date(2026, 11, 18), "November food"),
        ("Costco", "Groceries", 560.00, date(2026, 11, 14), "November groceries"),
        ("Shell Gas", "Transport", 235.00, date(2026, 11, 11), "November fuel"),
        ("Amazon", "Miscellaneous", 610.00, date(2026, 11, 9), "November misc"),
        ("Medical & Wellness", "Other", 330.00, date(2026, 11, 6), "November wellness"),
        ("Apparel Store", "Shopping", 145.00, date(2026, 11, 3), "November shopping"),
    ]
    for title, cat_name, amt, dt, notes in demo_expenses:
        db.session.add(
            Expense(
                user_id=user.id,
                category_id=cat_map[cat_name].id,
                title=title,
                amount=amt,
                expense_date=dt,
                notes=notes,
            )
        )

    demo_bills = [
        ("EB Bill (TNEB)", "Electricity", 1450.00, date(2026, 12, 15), "Monthly", "pending", "Monthly home electricity bill"),
        ("Phone Recharge (Jio)", "Mobile Recharge", 299.00, date(2026, 12, 14), "Monthly", "pending", "28-day mobile data & calls pack"),
        ("House Rent", "Rent", 8500.00, date(2026, 12, 5), "Monthly", "paid", "December monthly rent"),
        ("Fiber Wi-Fi", "Internet", 799.00, date(2026, 12, 22), "Monthly", "pending", "Broadband internet bill"),
    ]
    for title, btype, amt, dt, freq, status, notes in demo_bills:
        db.session.add(
            BillReminder(
                user_id=user.id,
                title=title,
                bill_type=btype,
                amount=amt,
                due_date=dt,
                frequency=freq,
                status=status,
                notes=notes,
            )
        )

    demo_savings = [
        ("Monthly Savings Vault", "Monthly Savings", 1000.00, 12000.00, date(2026, 12, 5), "Monthly", "Fixed monthly ₹1,000 savings"),
        ("Nifty 50 Mutual Funds SIP", "Mutual Funds", 3000.00, 50000.00, date(2026, 12, 5), "Monthly", "Long-term index mutual fund SIP"),
        ("Emergency Reserve", "Emergency Fund", 5000.00, 30000.00, date(2026, 12, 1), "One-time", "Rainy-day emergency fund"),
    ]
    for title, stype, amt, target, dt, freq, notes in demo_savings:
        db.session.add(
            Savings(
                user_id=user.id,
                title=title,
                savings_type=stype,
                amount=amt,
                target_amount=target,
                savings_date=dt,
                frequency=freq,
                notes=notes,
            )
        )

    db.session.commit()
    return user
