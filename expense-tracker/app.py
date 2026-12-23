from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, session
from database.db import (
    init_db, seed_db, get_user_by_email, get_user_by_id, create_user,
    get_expense_summary, get_recent_expenses, get_category_totals,
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = "spendly-dev-secret-key-change-in-production"


@app.context_processor
def inject_user():
    """Make user info available to all templates when logged in."""
    if session.get("user_id"):
        user = get_user_by_id(session["user_id"])
        if user:
            return {"user_name": user["name"], "user_email": user["email"]}
    return {}


@app.template_filter("inr")
def format_inr(amount):
    """Format an amount in rupees, showing paise only when needed."""
    text = f"{amount:,.2f}"
    return "₹" + text.removesuffix(".00")


@app.template_filter("nice_date")
def format_date(date_text):
    """Format a stored YYYY-MM-DD date like "May 28, 2026"."""
    date = datetime.strptime(date_text, "%Y-%m-%d")
    return f"{date:%B} {date.day}, {date.year}"


with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    if session.get("user_id"):
        return redirect(url_for("profile"))
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        # Extract form data
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        # Validate input
        if not name or not email or not password:
            return render_template("register.html", error="All fields are required")

        if len(password) < 8:
            return render_template("register.html", error="Password must be at least 8 characters")

        # Check for duplicate email
        existing_user = get_user_by_email(email)
        if existing_user:
            return render_template("register.html", error="Email already registered")

        # Create new user
        password_hash = generate_password_hash(password)
        create_user(name, email, password_hash)

        # Redirect to login page
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "POST":
        # Extract form data
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        # Validate input
        if not email or not password:
            return render_template("login.html", error="Email and password are required")

        # Look up user by email
        user = get_user_by_email(email)
        if not user:
            return render_template("login.html", error="Invalid email or password")

        # Verify password
        if not check_password_hash(user["password_hash"], password):
            return render_template("login.html", error="Invalid email or password")

        # Store user ID in session
        session["user_id"] = user["id"]

        # Redirect to profile page
        return redirect(url_for("profile"))

    return render_template("login.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    """Clear session and redirect to landing page."""
    session.pop("user_id", None)
    return redirect(url_for("landing"))


# --- Profile: transaction history ---
def build_transactions(user_id):
    """Return the user's 5 most recent expenses, newest first.

    Each item is a dict with raw values: date, description ("—" if empty),
    category and amount.
    """
    transactions = []
    for expense in get_recent_expenses(user_id):
        # The description is optional, so it may be None or blank
        description = expense["description"]
        if not description or not description.strip():
            description = "—"

        transactions.append({
            "date": expense["date"],
            "description": description,
            "category": expense["category"],
            "amount": expense["amount"],
        })
    return transactions
# --- End: transaction history ---


# --- Profile: summary stats ---
def build_summary(user_id, category_totals):
    """Return a dict of the user's headline numbers.

    Keys: total_spent, month_spent (current month), transaction_count,
    top_category (None if there are no expenses) and top_category_total.
    """
    current_month = datetime.now().strftime("%Y-%m")
    totals = get_expense_summary(user_id, current_month)

    # category_totals is sorted highest first, so the first row is the top one
    top_category = None
    top_category_total = 0
    if category_totals:
        top_category = category_totals[0]["category"]
        top_category_total = category_totals[0]["total"]

    return {
        "total_spent": totals["total_spent"],
        "month_spent": totals["month_spent"],
        "transaction_count": totals["transaction_count"],
        "top_category": top_category,
        "top_category_total": top_category_total,
    }
# --- End: summary stats ---


# --- Profile: category breakdown ---
def build_categories(category_totals):
    """Return a list of dicts with name, total and percent.

    percent is the category's share of all spending, as a whole number.
    """
    grand_total = sum(row["total"] for row in category_totals)

    categories = []
    for row in category_totals:
        # Avoid dividing by zero when every total is 0
        percent = round(row["total"] / grand_total * 100) if grand_total else 0
        categories.append({
            "name": row["category"],
            "total": row["total"],
            "percent": percent,
        })
    return categories
# --- End: category breakdown ---


@app.route("/profile")
def profile():
    """Display user profile page."""
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    user = get_user_by_id(user_id)
    if not user:
        # The account no longer exists. Clear the session, because /login
        # sends logged-in users back here and would cause a redirect loop.
        session.pop("user_id", None)
        return redirect(url_for("login"))

    # Pass only what the page needs, so the password hash never reaches it
    joined = datetime.strptime(user["created_at"], "%Y-%m-%d %H:%M:%S")
    user_info = {
        "name": user["name"],
        "email": user["email"],
        "member_since": joined.strftime("%B %Y"),
    }

    category_totals = get_category_totals(user_id)
    return render_template(
        "profile.html",
        user=user_info,
        summary=build_summary(user_id, category_totals),
        transactions=build_transactions(user_id),
        categories=build_categories(category_totals),
    )


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
