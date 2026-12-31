import re

import pytest

import app as app_module
import database.db as db


def add_user(name="Asha", email="asha@example.com"):
    return db.create_user(name, email, "secret-hash-value")


def log_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def get_expenses():
    """Return every expense as a list of plain dicts."""
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_details(page):
    """Return the details on the confirmation page as a dict."""
    return dict(re.findall(r"<dt>([^<]*)</dt>\s*<dd>([^<]*)</dd>", page))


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
    response = getattr(client, method)(f"/expenses/{expense_id}/delete")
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
    response = getattr(client, method)(f"/expenses/{expense_id}/delete")
    assert response.status_code == 404
    assert get_expenses() == before


@pytest.mark.parametrize("method", ["get", "post"])
@pytest.mark.parametrize("missing_id", [0, 999, db.MAX_ID, db.MAX_ID + 1, 10**30])
def test_missing_expense_is_not_found(client, expense_id, method, missing_id):
    before = get_expenses()
    response = getattr(client, method)(f"/expenses/{missing_id}/delete")
    assert response.status_code == 404
    assert get_expenses() == before


def test_delete_expense_checks_the_owner(client, expense_id):
    other_id = add_user("Ravi", "ravi@example.com")
    before = get_expenses()
    assert db.delete_expense(expense_id, other_id) is False
    assert get_expenses() == before


def test_delete_expense_handles_an_id_too_large_for_sqlite(user_id, expense_id):
    before = get_expenses()
    assert db.delete_expense(db.MAX_ID + 1, user_id) is False
    assert get_expenses() == before


def test_update_expense_handles_an_id_too_large_for_sqlite(user_id, expense_id):
    before = get_expenses()
    assert db.update_expense(db.MAX_ID + 1, user_id, 1, "Food", "2026-04-01") is False
    assert get_expenses() == before


# --- Confirmation page ---


def test_confirmation_page_shows_the_expense(client, expense_id):
    before = get_expenses()
    page = client.get(f"/expenses/{expense_id}/delete").get_data(as_text=True)
    assert get_details(page) == {
        "Amount": "₹1,250.50",
        "Category": "Food",
        "Date": "April 10, 2026",
        "Description": "Team lunch",
    }
    assert "This cannot be undone" in page
    assert f'<form method="POST" action="/expenses/{expense_id}/delete">' in page
    assert '<a href="/profile">Cancel</a>' in page
    # Opening the page must not delete anything
    assert get_expenses() == before


@pytest.mark.parametrize("description", [None, "", "   "])
def test_empty_description_is_shown_as_a_dash(client, user_id, description):
    expense_id = db.create_expense(user_id, 5, "Food", "2026-04-10", description)
    page = client.get(f"/expenses/{expense_id}/delete").get_data(as_text=True)
    assert get_details(page)["Description"] == "—"


# --- Deleting ---


def test_confirming_deletes_only_that_expense(client, user_id, expense_id):
    other_id = add_user("Ravi", "ravi@example.com")
    db.create_expense(user_id, 7, "Food", "2026-04-10", "Keep me")
    db.create_expense(other_id, 8, "Food", "2026-04-10", "Keep me too")
    _, second, third = get_expenses()

    # Any id or owner sent with the form is ignored
    data = {"id": third["id"], "user_id": other_id}
    response = client.post(f"/expenses/{expense_id}/delete", data=data)
    assert response.status_code == 302
    assert response.location == "/profile"
    assert get_expenses() == [second, third]


def test_deleting_twice_is_not_found(client, user_id, expense_id):
    db.create_expense(user_id, 7, "Food", "2026-04-10", "Keep me")
    url = f"/expenses/{expense_id}/delete"
    assert client.post(url).status_code == 302
    before = get_expenses()
    assert client.post(url).status_code == 404
    assert get_expenses() == before


def test_expense_deleted_during_the_request_is_not_found(
    client, expense_id, monkeypatch
):
    monkeypatch.setattr(app_module, "delete_expense_row", lambda *args: False)
    response = client.post(f"/expenses/{expense_id}/delete")
    assert response.status_code == 404
    assert "Expense deleted." not in client.get("/profile").get_data(as_text=True)


# --- Profile page ---


def test_profile_no_longer_includes_the_expense(client, user_id, expense_id):
    db.create_expense(user_id, 99.95, "Bills", "2026-04-12", "Water bill")
    page = client.post(
        f"/expenses/{expense_id}/delete", follow_redirects=True
    ).get_data(as_text=True)
    assert re.findall(r'role="status">([^<]*)<', page) == ["Expense deleted."]
    # Total spent, number of transactions and top category
    stats = re.findall(r'class="stat-value">([^<]*)<', page)
    assert stats == ["₹99.95", "1", "Bills"]
    assert re.findall(r'class="category-name">([^<]*)<', page) == ["Bills"]
    assert "Water bill" in page
    assert "Team lunch" not in page


def test_deleting_the_only_expense_leaves_an_empty_profile(client, expense_id):
    response = client.post(f"/expenses/{expense_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert "No expenses yet" in response.get_data(as_text=True)


@pytest.mark.parametrize("query, count", [("", 5), ("?start_date=2026-04-01", 7)])
def test_every_row_links_to_its_delete_page(client, user_id, query, count):
    ids = [
        db.create_expense(user_id, 1, "Food", f"2026-04-0{day}") for day in range(1, 8)
    ]
    page = client.get(f"/profile{query}").get_data(as_text=True)
    links = re.findall(r'href="/expenses/(\d+)/delete"', page)
    assert [int(link) for link in links] == ids[::-1][:count]


def test_delete_links_name_the_expense(client, user_id, expense_id):
    db.create_expense(user_id, 5, "Bills", "2026-04-09")
    page = client.get("/profile").get_data(as_text=True)
    assert 'aria-label="Delete Team lunch, April 10, 2026"' in page
    assert 'aria-label="Delete Bills, April 9, 2026"' in page


def test_html_in_description_is_escaped(client, user_id):
    attack = '"><script>alert(1)</script>'
    expense_id = db.create_expense(user_id, 5, "Food", "2026-04-10", attack)
    confirm_page = client.get(f"/expenses/{expense_id}/delete").get_data(as_text=True)
    profile_page = client.get("/profile").get_data(as_text=True)
    assert "&lt;script&gt;alert(1)" in confirm_page
    assert "<script>alert(1)" not in confirm_page
    assert "<script>alert(1)" not in profile_page
    assert 'aria-label="Delete &#34;&gt;&lt;script&gt;' in profile_page
