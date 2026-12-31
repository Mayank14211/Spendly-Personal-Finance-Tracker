import html
import re
from datetime import date, timedelta

import pytest

import app as app_module
import database.db as db
from app import CATEGORIES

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
    form = {
        "amount": "99.95",
        "category": "Bills",
        "date": "2026-04-12",
        "description": "Water bill",
    }
    form.update(changes)
    return form


def get_expenses():
    """Return every expense as a list of plain dicts."""
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def field_value(page, name):
    """Return the value of an input on the page, as the user would see it."""
    tag = re.search(rf'<input[^>]*name="{name}"[^>]*>', page).group()
    return html.unescape(re.search(r'value="([^"]*)"', tag).group(1))


def selected_categories(page):
    return re.findall(r'<option value="([^"]*)" selected>', page)


@pytest.fixture
def user_id(client):
    """A logged-in user."""
    user_id = add_user()
    log_in(client, user_id)
    return user_id


@pytest.fixture
def expense_id(user_id):
    """An expense that belongs to the logged-in user."""
    return db.create_expense(user_id, 1250.5, "Food", "2026-04-10", "Team lunch")


# --- Access ---


@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("session_user", [None, 999])
def test_no_valid_user_is_redirected(client, expense_id, method, session_user):
    before = get_expenses()
    log_in(client, session_user)
    response = getattr(client, method)(f"/expenses/{expense_id}/edit", data=make_form())
    assert response.status_code == 302
    assert response.location == "/login"
    with client.session_transaction() as session:
        assert not session.get("user_id")
    assert get_expenses() == before


@pytest.mark.parametrize("method", ["get", "post"])
def test_other_users_expense_is_not_found(client, user_id, method):
    other_id = add_user("Ravi", "ravi@example.com")
    expense_id = db.create_expense(other_id, 10, "Food", "2026-04-10", "Private")
    before = get_expenses()
    response = getattr(client, method)(f"/expenses/{expense_id}/edit", data=make_form())
    assert response.status_code == 404
    assert get_expenses() == before


@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("missing_id", [0, 999, db.MAX_ID, db.MAX_ID + 1, 10**30])
def test_missing_expense_is_not_found(client, expense_id, method, missing_id):
    before = get_expenses()
    response = getattr(client, method)(f"/expenses/{missing_id}/edit", data=make_form())
    assert response.status_code == 404
    assert get_expenses() == before


def test_expense_deleted_while_saving_is_not_found(client, expense_id, monkeypatch):
    monkeypatch.setattr(app_module, "update_expense", lambda *args, **kwargs: False)
    response = client.post(f"/expenses/{expense_id}/edit", data=make_form())
    assert response.status_code == 404


def test_update_expense_checks_the_owner(client, expense_id):
    other_id = add_user("Ravi", "ravi@example.com")
    before = get_expenses()
    assert db.update_expense(expense_id, other_id, 1, "Food", "2026-04-01") is False
    assert get_expenses() == before


# --- Form page ---


def test_form_shows_saved_values(client, expense_id):
    before = get_expenses()
    page = client.get(f"/expenses/{expense_id}/edit").get_data(as_text=True)
    assert field_value(page, "amount") == "1250.50"
    assert selected_categories(page) == ["Food"]
    assert field_value(page, "date") == "2026-04-10"
    assert field_value(page, "description") == "Team lunch"
    assert f'action="/expenses/{expense_id}/edit"' in page
    assert "Save changes" in page
    assert 'role="alert"' not in page
    for category in CATEGORIES:
        assert f'<option value="{category}"' in page
    assert get_expenses() == before


def test_missing_description_is_an_empty_field(client, user_id):
    expense_id = db.create_expense(user_id, 5, "Food", "2026-04-10")
    page = client.get(f"/expenses/{expense_id}/edit").get_data(as_text=True)
    assert field_value(page, "description") == ""


def test_unknown_category_must_be_replaced(client, user_id):
    expense_id = db.create_expense(user_id, 5, "Mystery", "2026-04-10")
    url = f"/expenses/{expense_id}/edit"
    page = client.get(url).get_data(as_text=True)
    assert selected_categories(page) == []

    page = client.post(url, data=make_form(category="Mystery")).get_data(as_text=True)
    assert CATEGORY_ERROR in page
    assert get_expenses()[0]["category"] == "Mystery"

    assert client.post(url, data=make_form(category="Other")).status_code == 302
    assert get_expenses()[0]["category"] == "Other"


# --- Saving ---


def test_valid_edit_changes_only_that_expense(client, user_id, expense_id):
    db.create_expense(user_id, 7, "Food", "2026-04-10", "Keep me")
    first, second = get_expenses()

    # Any id, owner or creation time sent with the form is ignored
    data = make_form(id="2", user_id="999", created_at="2000-01-01 00:00:00")
    response = client.post(f"/expenses/{expense_id}/edit", data=data)
    assert response.status_code == 302
    assert response.location == "/profile"

    changes = {
        "amount": 99.95,
        "category": "Bills",
        "date": "2026-04-12",
        "description": "Water bill",
    }
    assert get_expenses() == [{**first, **changes}, second]


def test_saving_without_changes_works(client, expense_id):
    before = get_expenses()
    url = f"/expenses/{expense_id}/edit"
    page = client.get(url).get_data(as_text=True)
    data = {name: field_value(page, name) for name in ("amount", "date", "description")}
    data["category"] = selected_categories(page)[0]
    assert client.post(url, data=data).status_code == 302
    assert get_expenses() == before


def test_blank_description_is_saved_as_null(client, expense_id):
    client.post(f"/expenses/{expense_id}/edit", data=make_form(description="   "))
    assert get_expenses()[0]["description"] is None
    assert "<td>—</td>" in client.get("/profile").get_data(as_text=True)


# --- Validation ---


@pytest.mark.parametrize(
    "changes, error",
    [
        ({"amount": ""}, AMOUNT_ERROR),
        ({"amount": "0"}, AMOUNT_ERROR),
        ({"amount": "nan"}, AMOUNT_ERROR),
        ({"amount": "10000000.01"}, MAX_ERROR),
        ({"amount": "1.234"}, DECIMALS_ERROR),
        ({"category": ""}, CATEGORY_ERROR),
        ({"date": ""}, DATE_ERROR),
        ({"date": "2026-02-30"}, DATE_ERROR),
        ({"date": (date.today() + timedelta(days=2)).isoformat()}, FUTURE_ERROR),
        ({"description": "x" * 201}, DESCRIPTION_ERROR),
    ],
)
def test_invalid_edit_keeps_entered_values(client, expense_id, changes, error):
    before = get_expenses()
    form = make_form(**changes)
    response = client.post(f"/expenses/{expense_id}/edit", data=form)
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert re.findall(r'role="alert">([^<]*)<', page) == [error]
    for name in ("amount", "date", "description"):
        assert field_value(page, name) == form[name]
    assert selected_categories(page) == ([form["category"]] if form["category"] else [])
    assert get_expenses() == before


# --- Profile page ---


def test_profile_shows_the_new_values(client, expense_id):
    page = client.post(
        f"/expenses/{expense_id}/edit", data=make_form(), follow_redirects=True
    ).get_data(as_text=True)
    assert re.findall(r'role="status">([^<]*)<', page) == ["Expense updated."]
    assert '<span class="stat-value">₹99.95</span>' in page
    assert re.findall(r'class="category-name">([^<]*)<', page) == ["Bills"]
    assert "Water bill" in page
    assert "Team lunch" not in page
    assert "1,250.50" not in page


@pytest.mark.parametrize("query, count", [("", 5), ("?start_date=2026-04-01", 7)])
def test_every_row_links_to_its_edit_page(client, user_id, query, count):
    ids = [
        db.create_expense(user_id, 1, "Food", f"2026-04-0{day}") for day in range(1, 8)
    ]
    page = client.get(f"/profile{query}").get_data(as_text=True)
    links = re.findall(r'href="/expenses/(\d+)/edit"', page)
    assert [int(link) for link in links] == ids[::-1][:count]


def test_edit_links_name_the_expense(client, user_id, expense_id):
    db.create_expense(user_id, 5, "Bills", "2026-04-09")
    page = client.get("/profile").get_data(as_text=True)
    assert 'aria-label="Edit Team lunch, April 10, 2026"' in page
    assert 'aria-label="Edit Bills, April 9, 2026"' in page


def test_html_in_description_is_escaped(client, expense_id):
    attack = '"><script>alert(1)</script>'
    url = f"/expenses/{expense_id}/edit"
    client.post(url, data=make_form(description=attack))
    form_page = client.get(url).get_data(as_text=True)
    profile_page = client.get("/profile").get_data(as_text=True)
    assert field_value(form_page, "description") == attack
    assert "<script>alert(1)" not in form_page
    assert "<script>alert(1)" not in profile_page
    assert 'aria-label="Edit &#34;&gt;&lt;script&gt;' in profile_page
