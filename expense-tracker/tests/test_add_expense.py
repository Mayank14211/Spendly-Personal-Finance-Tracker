from datetime import date, datetime, timedelta

import pytest

import database.db as db
from app import CATEGORIES, validate_expense

TODAY = date(2026, 4, 15)

AMOUNT_ERROR = "Please enter an amount greater than 0."
MAX_ERROR = "Amount must be ₹10,000,000 or less."
DECIMALS_ERROR = "Amount can have at most 2 decimal places."
CATEGORY_ERROR = "Please choose a category."
DATE_ERROR = "Please enter a valid date."
FUTURE_ERROR = "Date cannot be in the future."
DESCRIPTION_ERROR = "Description must be 200 characters or less."


def add_user(name="Asha", email="asha@example.com"):
    return db.create_user(name, email, "secret-hash-value")


def log_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def make_form(**changes):
    """Return valid form data with some fields changed."""
    form = {"amount": "250.50", "category": "Food", "date": "2026-04-10", "description": "Team lunch"}
    form.update(changes)
    return form


def get_expenses():
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()
    conn.close()
    return rows


# --- Access ---

@pytest.mark.parametrize("method", ["get", "post"])
def test_logged_out_user_is_redirected(client, method):
    response = getattr(client, method)("/expenses/add", data=make_form())
    assert response.status_code == 302
    assert response.location == "/login"
    assert get_expenses() == []


@pytest.mark.parametrize("method", ["get", "post"])
def test_deleted_user_is_logged_out(client, method):
    log_in(client, 999)
    response = getattr(client, method)("/expenses/add", data=make_form())
    assert response.status_code == 302
    assert response.location == "/login"
    with client.session_transaction() as session:
        assert "user_id" not in session
    assert get_expenses() == []


# --- Form page ---

def test_form_shows_categories_and_today(client):
    log_in(client, add_user())
    # Read the date on both sides, in case the test runs at midnight
    before = datetime.now().date().isoformat()
    page = client.get("/expenses/add").get_data(as_text=True)
    after = datetime.now().date().isoformat()

    assert CATEGORIES == ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]
    for category in CATEGORIES:
        assert f'<option value="{category}">{category}</option>' in page
    assert any(f'value="{day}"' in page and f'max="{day}"' in page for day in (before, after))
    assert " selected" not in page
    assert 'role="alert"' not in page


def test_profile_links_to_form_without_expenses(client):
    log_in(client, add_user())
    page = client.get("/profile").get_data(as_text=True)
    assert "No expenses yet" in page
    assert 'href="/expenses/add"' in page


# --- Saving ---

def test_valid_expense_is_saved_and_shown_on_profile(client):
    user_id = add_user()
    log_in(client, user_id)

    response = client.post("/expenses/add", data=make_form())
    assert response.status_code == 302
    assert response.location == "/profile"

    rows = get_expenses()
    assert len(rows) == 1
    assert dict(rows[0], created_at=None) == {
        "id": 1, "user_id": user_id, "amount": 250.5, "category": "Food",
        "date": "2026-04-10", "description": "Team lunch", "created_at": None,
    }

    page = client.get("/profile").get_data(as_text=True)
    assert "Expense added." in page
    # Shown as the total, the top category total, the transaction and the breakdown
    assert page.count("₹250.50") == 4
    assert "Team lunch" in page and "April 10, 2026" in page and "100%" in page

    # Refreshing shows the message only once and saves nothing more
    page = client.get("/profile").get_data(as_text=True)
    assert "Expense added." not in page
    assert len(get_expenses()) == 1


def test_forged_user_id_is_ignored(client):
    user_id = add_user()
    other_id = add_user("Ravi", "ravi@example.com")
    log_in(client, user_id)
    client.post("/expenses/add", data=make_form(user_id=other_id))
    assert [row["user_id"] for row in get_expenses()] == [user_id]


def test_blank_description_is_saved_as_null(client):
    log_in(client, add_user())
    client.post("/expenses/add", data=make_form(description="   "))
    assert get_expenses()[0]["description"] is None
    assert "<td>—</td>" in client.get("/profile").get_data(as_text=True)


def test_fields_are_trimmed(client):
    log_in(client, add_user())
    client.post("/expenses/add", data=make_form(amount=" 5 ", date=" 2026-04-10 ", description=" Tea "))
    row = get_expenses()[0]
    assert (row["amount"], row["date"], row["description"]) == (5, "2026-04-10", "Tea")


def test_today_is_accepted_and_tomorrow_is_rejected(client):
    log_in(client, add_user())
    today = datetime.now().date()

    assert client.post("/expenses/add", data=make_form(date=today.isoformat())).status_code == 302
    # Two days ahead, so the test still holds if midnight passes
    later = (today + timedelta(days=2)).isoformat()
    response = client.post("/expenses/add", data=make_form(date=later))
    assert response.status_code == 200
    assert FUTURE_ERROR in response.get_data(as_text=True)
    assert len(get_expenses()) == 1


# --- Validation ---

INVALID_FIELDS = [
    *[("amount", text, AMOUNT_ERROR) for text in ("", "abc", "nan", "snan", "inf", "-inf", "1,000", "0", "-5")],
    *[("amount", text, MAX_ERROR) for text in ("10000000.01", "1e999", "10000000.001")],
    *[("amount", text, DECIMALS_ERROR) for text in ("1.234", "0.001", "1e-999")],
    *[("category", text, CATEGORY_ERROR) for text in ("", "food", "Travel")],
    *[("date", text, DATE_ERROR) for text in ("", "abc", "2026-02-30", "10/04/2026")],
    ("date", "9999-12-31", FUTURE_ERROR),
    ("description", "x" * 201, DESCRIPTION_ERROR),
]


@pytest.mark.parametrize("field, value, error", INVALID_FIELDS)
def test_invalid_field_shows_error_and_keeps_values(client, field, value, error):
    log_in(client, add_user())
    form = make_form(**{field: value})
    response = client.post("/expenses/add", data=form)
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert f'role="alert">{error}</div>' in page
    assert get_expenses() == []
    for name in ("amount", "date", "description"):
        assert f'value="{form[name]}"' in page
    if form["category"] in CATEGORIES:
        assert f'value="{form["category"]}" selected' in page


@pytest.mark.parametrize("field, error", [
    ("amount", AMOUNT_ERROR), ("category", CATEGORY_ERROR), ("date", DATE_ERROR),
])
def test_missing_field_counts_as_blank(client, field, error):
    log_in(client, add_user())
    form = make_form()
    del form[field]
    response = client.post("/expenses/add", data=form)
    assert response.status_code == 200
    assert error in response.get_data(as_text=True)
    assert get_expenses() == []


def test_first_error_is_shown():
    form = {"amount": "", "category": "", "date": "", "description": "x" * 201}
    fixes = [("amount", "5", AMOUNT_ERROR), ("category", "Food", CATEGORY_ERROR),
             ("date", "2026-04-10", DATE_ERROR), ("description", "", DESCRIPTION_ERROR)]
    for field, valid_value, error in fixes:
        assert validate_expense(form, TODAY) == (None, error)
        form[field] = valid_value
    assert validate_expense(form, TODAY)[1] is None


@pytest.mark.parametrize("field, value, saved", [
    ("amount", "0.01", 0.01),
    ("amount", "10000000", 10_000_000),
    ("amount", "5.000", 5),
    ("description", "x" * 200, "x" * 200),
    ("date", "2026-04-15", "2026-04-15"),
    ("date", "2026-4-1", "2026-04-01"),
])
def test_values_at_the_limits_are_accepted(field, value, saved):
    expense, error = validate_expense(make_form(**{field: value}), TODAY)
    assert error is None
    assert expense[field] == saved


def test_day_after_today_is_rejected():
    assert validate_expense(make_form(date="2026-04-16"), TODAY) == (None, FUTURE_ERROR)


# --- Escaping ---

def test_html_is_escaped_on_both_pages(client):
    log_in(client, add_user())
    html = '"><script>alert(1)</script>'

    form_page = client.post("/expenses/add", data=make_form(amount="", description=html)).get_data(as_text=True)
    client.post("/expenses/add", data=make_form(description=html))
    profile_page = client.get("/profile").get_data(as_text=True)

    for page in (form_page, profile_page):
        assert "<script>alert(1)</script>" not in page
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
