from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    monthly_limit = db.Column(db.Numeric(12, 2), nullable=False, default=4000.00)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    categories = db.relationship("Category", backref="user", lazy=True, cascade="all, delete-orphan")
    expenses = db.relationship("Expense", backref="user", lazy=True, cascade="all, delete-orphan")
    incomes = db.relationship("Income", backref="user", lazy=True, cascade="all, delete-orphan")
    budgets = db.relationship("Budget", backref="user", lazy=True, cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "monthly_limit": float(self.monthly_limit or 0),
        }


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    color = db.Column(db.String(20), nullable=False, default="#8b5cf6")
    icon = db.Column(db.String(50), nullable=False, default="tag")
    created_at = db.Column(db.DateTime, default=utcnow)

    __table_args__ = (db.UniqueConstraint("user_id", "name", name="uq_user_category"),)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "color": self.color,
            "icon": self.icon,
        }


class Expense(db.Model):
    __tablename__ = "expenses"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    expense_date = db.Column(db.Date, nullable=False, index=True)
    member_name = db.Column(db.String(100), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    category = db.relationship("Category", lazy="joined")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else "Other",
            "category_color": self.category.color if self.category else "#ec4899",
            "category_icon": self.category.icon if self.category else "tag",
            "title": self.title,
            "amount": float(self.amount),
            "expense_date": self.expense_date.isoformat(),
            "member_name": self.member_name or "",
            "notes": self.notes or "",
            "type": "expense",
        }


class Income(db.Model):
    __tablename__ = "income"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    source = db.Column(db.String(150), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    income_date = db.Column(db.Date, nullable=False, index=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.source,
            "source": self.source,
            "category_name": "Income",
            "category_color": "#10b981",
            "amount": float(self.amount),
            "income_date": self.income_date.isoformat(),
            "date": self.income_date.isoformat(),
            "notes": self.notes or "",
            "type": "income",
        }


class Budget(db.Model):
    __tablename__ = "budgets"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id", ondelete="CASCADE"), nullable=True)
    month = db.Column(db.String(7), nullable=False)  # YYYY-MM
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    category = db.relationship("Category", lazy="joined")

    __table_args__ = (db.UniqueConstraint("user_id", "category_id", "month", name="uq_user_cat_month"),)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else "Total Budget",
            "category_color": self.category.color if self.category else "#8b5cf6",
            "month": self.month,
            "amount": float(self.amount),
        }


class BillReminder(db.Model):
    __tablename__ = "bill_reminders"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    bill_type = db.Column(db.String(60), nullable=False, default="Other")
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    due_date = db.Column(db.Date, nullable=False, index=True)
    frequency = db.Column(db.String(30), nullable=False, default="Monthly")
    status = db.Column(db.String(20), nullable=False, default="pending")
    paid_at = db.Column(db.DateTime, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    def to_dict(self, ref_date=None):
        today = ref_date or datetime.now(timezone.utc).date()
        days_left = (self.due_date - today).days
        if self.status == "paid":
            urgency = "paid"
        elif days_left < 0:
            urgency = "overdue"
        elif days_left <= 30:
            urgency = "due_soon"
        else:
            urgency = "upcoming"

        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "bill_type": self.bill_type,
            "amount": float(self.amount),
            "due_date": self.due_date.isoformat(),
            "frequency": self.frequency,
            "status": self.status,
            "urgency": urgency,
            "days_left": days_left,
            "paid_at": self.paid_at.isoformat() if self.paid_at else None,
            "notes": self.notes or "",
        }


class Savings(db.Model):
    __tablename__ = "savings"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    savings_type = db.Column(db.String(60), nullable=False, default="Monthly Savings")
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    target_amount = db.Column(db.Numeric(12, 2), nullable=True)
    savings_date = db.Column(db.Date, nullable=False, index=True)
    frequency = db.Column(db.String(30), nullable=False, default="Monthly")
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    def to_dict(self):
        amt = float(self.amount)
        target = float(self.target_amount) if self.target_amount else None
        progress_pct = round(min(100.0, (amt / target) * 100.0), 1) if target and target > 0 else None
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "savings_type": self.savings_type,
            "amount": amt,
            "target_amount": target,
            "progress_pct": progress_pct,
            "savings_date": self.savings_date.isoformat(),
            "frequency": self.frequency,
            "notes": self.notes or "",
        }


class PlannedExpense(db.Model):
    __tablename__ = "planned_expenses"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    month = db.Column(db.String(7), nullable=False, index=True)  # YYYY-MM
    title = db.Column(db.String(150), nullable=False)
    category_name = db.Column(db.String(80), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "month": self.month,
            "title": self.title,
            "category_name": self.category_name,
            "amount": float(self.amount),
            "notes": self.notes or "",
        }


class FamilyMember(db.Model):
    __tablename__ = "family_members"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    relation = db.Column(db.String(60), nullable=False, default="Family")
    monthly_contribution = db.Column(db.Numeric(12, 2), nullable=False, default=0.00)
    avatar_color = db.Column(db.String(20), nullable=False, default="#a855f7")
    created_at = db.Column(db.DateTime, default=utcnow)

    __table_args__ = (db.UniqueConstraint("user_id", "name", name="uq_user_family_member"),)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "relation": self.relation,
            "monthly_contribution": float(self.monthly_contribution or 0),
            "avatar_color": self.avatar_color,
        }
