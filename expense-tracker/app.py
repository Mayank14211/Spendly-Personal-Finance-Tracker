import calendar
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from flask import (
    Flask,
    abort,
    flash,
    render_template,
    request,
    redirect,
    url_for,
    session,
)
from database.db import (
    init_db,
    seed_db,
    get_user_by_email,
    get_user_by_id,
    create_user,
    create_expense,
    get_expense,
    update_expense,
    # Renamed because the delete_expense route below would replace it
    delete_expense as delete_expense_row,
    get_expense_summary,
    get_recent_expenses,
    get_category_totals,
)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = "spendly-dev-secret-key-change-in-production"


def get_logged_in_user():
    """Return the logged-in user's row, or None if nobody is logged in."""
    user_id = session.get("user_id")
    if not user_id:
        return None

    user = get_user_by_id(user_id)
    if not user:
        # The account no longer exists. Clear the session, because /login
        # sends logged-in users to /profile and would cause a redirect loop.
        session.pop("user_id", None)
    return user


@app.context_processor
def inject_user():
    """Make user info available to all templates when logged in."""
    user = get_logged_in_user()
    if user:
        return {"user_name": user["name"], "user_email": user["email"]}
    return {}


@app.template_filter("inr")
def format_inr(amount):
    """Format an amount in rupees, showing paise only when needed."""
    text = f"{amount:,.2f}"
    return "₹" + text.removesuffix(".00")


def format_day(date_text, month_format):
    """Format a YYYY-MM-DD date, using month_format for the month name."""
    date = datetime.strptime(date_text, "%Y-%m-%d")
    return f"{date.strftime(month_format)} {date.day}, {date.year}"


@app.template_filter("nice_date")
def format_date(date_text):
    """Format a stored YYYY-MM-DD date like "May 28, 2026"."""
    return format_day(date_text, "%B")


@app.template_filter("or_dash")
def or_dash(text):
    """Return the text, or "—" if it is None or blank."""
    return text if text and text.strip() else "—"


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
            return render_template(
                "register.html", error="Password must be at least 8 characters"
            )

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
            return render_template(
                "login.html", error="Email and password are required"
            )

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


@app.route("/logout")
def logout():
    """Clear session and redirect to landing page."""
    session.pop("user_id", None)
    return redirect(url_for("landing"))


# ------------------------------------------------------------------ #
# Profile page                                                        #
# ------------------------------------------------------------------ #

# How many transactions to show when no date filter is active
RECENT_LIMIT = 5


# --- Profile: date filter ---
def parse_date(text):
    """Return a date as "YYYY-MM-DD" text, or None if it is blank.

    Raises ValueError if the text is not a real date.
    """
    text = text.strip()
    if not text:
        return None
    # isoformat() adds missing zeros, so dates compare correctly as text
    return datetime.strptime(text, "%Y-%m-%d").date().isoformat()


def short_date(date_text):
    """Format a YYYY-MM-DD date like "Apr 1, 2026"."""
    return format_day(date_text, "%b")


def build_date_label(start_date, end_date):
    """Describe a date range in words. Either date may be None."""
    if start_date and end_date:
        return f"{short_date(start_date)} – {short_date(end_date)}"
    if start_date:
        return f"From {short_date(start_date)}"
    if end_date:
        return f"Up to {short_date(end_date)}"
    return "All time"


def build_presets(today, start_date, end_date, has_error=False):
    """Return the quick filters as a list of dicts: name, url, is_selected."""
    last_day = calendar.monthrange(today.year, today.month)[1]
    ranges = [
        ("All time", None, None),
        ("This month", today.replace(day=1), today.replace(day=last_day)),
        # Today counts as one of the days, so go back one day fewer
        ("Last 30 days", today - timedelta(days=29), today),
        ("Last 90 days", today - timedelta(days=89), today),
    ]

    presets = []
    for name, first, last in ranges:
        first = first.isoformat() if first else None
        last = last.isoformat() if last else None
        presets.append(
            {
                "name": name,
                # url_for leaves out parameters that are None
                "url": url_for("profile", start_date=first, end_date=last),
                "is_selected": not has_error
                and (first, last) == (start_date, end_date),
            }
        )
    return presets


def build_date_filter(start_text, end_text, today):
    """Validate the requested dates and return everything the filter bar needs.

    If the dates are invalid, the filter is dropped and "error" says why.
    """
    error = None
    try:
        start_date = parse_date(start_text)
        end_date = parse_date(end_text)
    except ValueError:
        error = "Please enter valid dates."
    else:
        if start_date and end_date and start_date > end_date:
            error = "Start date must be on or before end date."

    if error:
        start_date = end_date = None

    return {
        "start_date": start_date or "",
        "end_date": end_date or "",
        "is_active": bool(start_date or end_date),
        "label": build_date_label(start_date, end_date),
        "presets": build_presets(today, start_date, end_date, bool(error)),
        "error": error,
    }


# --- End: date filter ---


# --- Profile: transaction history ---
def build_transactions(user_id, limit=RECENT_LIMIT, start_date=None, end_date=None):
    """Return the user's most recent expenses, newest first.

    limit=None returns every expense in the date range.
    Each item is a dict with raw values: id, date, description ("—" if empty),
    label (the description, or the category if empty), category and amount.
    """
    transactions = []
    for expense in get_recent_expenses(user_id, limit, start_date, end_date):
        # The description is optional, so name the expense by category without it
        description = or_dash(expense["description"])
        label = expense["category"] if description == "—" else description

        transactions.append(
            {
                "id": expense["id"],
                "date": expense["date"],
                "description": description,
                "label": label,
                "category": expense["category"],
                "amount": expense["amount"],
            }
        )
    return transactions


# --- End: transaction history ---


# --- Profile: summary stats ---
def build_summary(user_id, category_totals, start_date=None, end_date=None, today=None):
    """Return a dict of the user's headline numbers for a date range.

    Keys: total_spent, month_spent (current month), transaction_count,
    top_category (None if there are no expenses) and top_category_total.
    today decides the current month, and defaults to the real date.
    """
    today = today or datetime.now().date()
    current_month = today.strftime("%Y-%m")
    totals = get_expense_summary(user_id, current_month, start_date, end_date)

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

    percent is the category's share of the spending passed in, as a whole number.
    """
    grand_total = sum(row["total"] for row in category_totals)

    categories = []
    for row in category_totals:
        # Avoid dividing by zero when every total is 0
        percent = round(row["total"] / grand_total * 100) if grand_total else 0
        categories.append(
            {
                "name": row["category"],
                "total": row["total"],
                "percent": percent,
            }
        )
    return categories


# --- End: category breakdown ---


@app.route("/profile")
def profile():
    """Display user profile page."""
    user = get_logged_in_user()
    if not user:
        return redirect(url_for("login"))
    user_id = user["id"]

    # Pass only what the page needs, so the password hash never reaches it
    joined = datetime.strptime(user["created_at"], "%Y-%m-%d %H:%M:%S")
    user_info = {
        "name": user["name"],
        "email": user["email"],
        "member_since": joined.strftime("%B %Y"),
    }

    today = datetime.now().date()
    date_filter = build_date_filter(
        request.args.get("start_date", ""),
        request.args.get("end_date", ""),
        today,
    )
    # The queries expect None, not "", when there is no date
    start_date = date_filter["start_date"] or None
    end_date = date_filter["end_date"] or None
    # List every match when filtering, so the rows agree with the totals
    limit = None if date_filter["is_active"] else RECENT_LIMIT

    category_totals = get_category_totals(user_id, start_date, end_date)
    return render_template(
        "profile.html",
        user=user_info,
        summary=build_summary(user_id, category_totals, start_date, end_date, today),
        transactions=build_transactions(user_id, limit, start_date, end_date),
        categories=build_categories(category_totals),
        # Lowercase, to match the CSS class names
        known_categories=[name.lower() for name in CATEGORIES],
        date_filter=date_filter,
    )


# ------------------------------------------------------------------ #
# Expense form (shared by add and edit)                               #
# ------------------------------------------------------------------ #

CATEGORIES = [
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
]
MAX_AMOUNT = 10_000_000
MAX_DESCRIPTION_LENGTH = 200


def read_expense_form():
    """Return the submitted expense fields as a dict of trimmed text."""
    fields = ["amount", "category", "date", "description"]
    return {name: request.form.get(name, "").strip() for name in fields}


def validate_expense(form, today):
    """Check the submitted text and return (expense, error).

    form is a dict of trimmed text: amount, category, date, description.
    If it is valid, expense is a dict ready to save and error is None.
    Otherwise expense is None and error is the message to show.
    """
    # Decimal keeps the exact digits typed, so decimal places can be checked
    try:
        amount = Decimal(form["amount"])
    except InvalidOperation:
        return None, "Please enter an amount greater than 0."
    # Decimal also accepts "nan" and "inf", which are not real amounts
    if not amount.is_finite() or amount <= 0:
        return None, "Please enter an amount greater than 0."
    if amount > MAX_AMOUNT:
        return None, f"Amount must be {format_inr(MAX_AMOUNT)} or less."
    if amount != round(amount, 2):
        return None, "Amount can have at most 2 decimal places."

    if form["category"] not in CATEGORIES:
        return None, "Please choose a category."

    try:
        date = parse_date(form["date"])
    except ValueError:
        date = None
    if not date:
        return None, "Please enter a valid date."
    if date > today.isoformat():
        return None, "Date cannot be in the future."

    if len(form["description"]) > MAX_DESCRIPTION_LENGTH:
        return None, f"Description must be {MAX_DESCRIPTION_LENGTH} characters or less."

    return {
        "amount": float(amount),
        "category": form["category"],
        "date": date,
        "description": form["description"] or None,
    }, None


def render_expense_form(template, form, error, today, **extra):
    """Render the add or edit page with everything the shared fields need."""
    return render_template(
        template,
        form=form,
        error=error,
        categories=CATEGORIES,
        today=today.isoformat(),
        max_amount=MAX_AMOUNT,
        max_description_length=MAX_DESCRIPTION_LENGTH,
        **extra,
    )


# ------------------------------------------------------------------ #
# Add expense                                                         #
# ------------------------------------------------------------------ #


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    """Show the add expense form and save submitted expenses."""
    user = get_logged_in_user()
    if not user:
        return redirect(url_for("login"))

    today = datetime.now().date()
    form = {"amount": "", "category": "", "date": today.isoformat(), "description": ""}
    error = None

    if request.method == "POST":
        form = read_expense_form()
        expense, error = validate_expense(form, today)
        if not error:
            create_expense(user["id"], **expense)
            flash("Expense added.")
            # Redirect so that refreshing the page doesn't save it again
            return redirect(url_for("profile"))

    return render_expense_form("add_expense.html", form, error, today)


# ------------------------------------------------------------------ #
# Edit expense                                                        #
# ------------------------------------------------------------------ #


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    """Show the edit form for one of the user's expenses and save changes."""
    user = get_logged_in_user()
    if not user:
        return redirect(url_for("login"))

    # Another user's expense gets the same 404 as one that doesn't exist
    saved = get_expense(id, user["id"])
    if not saved:
        abort(404)

    today = datetime.now().date()
    form = {
        "amount": f"{saved['amount']:.2f}",
        "category": saved["category"],
        "date": saved["date"],
        "description": saved["description"] or "",
    }
    error = None

    if request.method == "POST":
        form = read_expense_form()
        expense, error = validate_expense(form, today)
        if not error:
            # The expense may have been deleted since it was loaded above
            if not update_expense(id, user["id"], **expense):
                abort(404)
            flash("Expense updated.")
            return redirect(url_for("profile"))

    return render_expense_form("edit_expense.html", form, error, today, expense_id=id)


# ------------------------------------------------------------------ #
# Delete expense                                                      #
# ------------------------------------------------------------------ #


@app.route("/expenses/<int:id>/delete", methods=["GET", "POST"])
def delete_expense(id):
    """Ask the user to confirm, then delete one of their expenses."""
    user = get_logged_in_user()
    if not user:
        return redirect(url_for("login"))

    # Another user's expense gets the same 404 as one that doesn't exist
    expense = get_expense(id, user["id"])
    if not expense:
        abort(404)

    # Only POST deletes, so opening a link can never remove data
    if request.method == "POST":
        # The expense may have been deleted since it was loaded above
        if not delete_expense_row(id, user["id"]):
            abort(404)
        flash("Expense deleted.")
        return redirect(url_for("profile"))

    return render_template("delete_expense.html", expense=expense)


if __name__ == "__main__":
    app.run(debug=True, port=5001)
