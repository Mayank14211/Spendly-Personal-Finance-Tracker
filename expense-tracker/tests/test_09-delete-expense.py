"""Tests for Step 09: Delete Expense, based on .claude/specs/09-delete-expense.md."""

from datetime import date
from html.parser import HTMLParser

import pytest

import database.db as db

SUCCESS = "Expense deleted."
ATTACK = '"><script>alert("x")</script>'


class Page(HTMLParser):
    """Collects what a user sees or can click, without relying on CSS classes."""

    def __init__(self, response):
        super().__init__()
        self.links = []  # one dict of attributes per <a>, plus its "text"
        self.forms = []  # one dict of attributes per <form>, plus its "text"
        self.script_text = ""
        self.heading = ""
        self.title = ""
        self.text = ""
        self.open_tags = []
        self.feed(response.get_data(as_text=True))
        self.close()
        self.text = " ".join(self.text.split())

    def handle_starttag(self, tag, attrs):
        if tag in ("a", "form"):
            found = self.links if tag == "a" else self.forms
            found.append({**dict(attrs), "text": ""})
        if tag in ("a", "form", "h1", "title", "script", "style"):
            self.open_tags.append(tag)

    def handle_endtag(self, tag):
        if tag in self.open_tags:
            self.open_tags.remove(tag)

    def handle_data(self, data):
        if "script" in self.open_tags:
            self.script_text += data
            return
        if "style" in self.open_tags:
            return
        if "title" in self.open_tags:
            self.title += data
            return
        self.text += data + " "
        if "h1" in self.open_tags:
            self.heading += data
        if "a" in self.open_tags:
            self.links[-1]["text"] += data
        if "form" in self.open_tags:
            self.forms[-1]["text"] += data

    def expense_links(self, action):
        """Return the links to /expenses/<id>/<action>, in page order."""
        return [
            link
            for link in self.links
            if link.get("href", "").startswith("/expenses/")
            and link["href"].endswith(f"/{action}")
        ]


def delete_url(expense_id):
    return f"/expenses/{expense_id}/delete"


def add_user(name="Asha", email="asha@example.com"):
    return db.create_user(name, email, "secret-hash-value")


def log_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def get_rows(table="expenses"):
    """Return every row of a table as plain dicts."""
    queries = {
        "expenses": "SELECT * FROM expenses ORDER BY id",
        "users": "SELECT * FROM users ORDER BY id",
    }
    conn = db.get_db()
    rows = conn.execute(queries[table]).fetchall()
    conn.close()
    return [dict(row) for row in rows]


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


# --- Access control ---


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_logged_out_user_is_redirected_and_nothing_is_deleted(client, method):
    expense_id = db.create_expense(add_user(), 10, "Food", "2026-04-10", "Lunch")
    before = get_rows()
    response = client.open(delete_url(expense_id), method=method)
    assert response.status_code == 302
    assert response.location == "/login"
    assert get_rows() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_login_is_checked_before_the_expense_exists(client, method):
    response = client.open(delete_url(999), method=method)
    assert response.status_code == 302
    assert response.location == "/login"


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_session_of_a_deleted_user_is_cleared(client, expense_id, method):
    before = get_rows()
    log_in(client, 999)
    response = client.open(delete_url(expense_id), method=method)
    assert response.status_code == 302
    assert response.location == "/login"
    with client.session_transaction() as session:
        assert "user_id" not in session
    assert get_rows() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_other_users_expense_looks_the_same_as_a_missing_one(client, user_id, method):
    other_id = add_user("Ravi", "ravi@example.com")
    other_expense = db.create_expense(other_id, 10, "Food", "2026-04-10", "Private")
    before = get_rows()
    other = client.open(delete_url(other_expense), method=method)
    missing = client.open(delete_url(999), method=method)
    assert other.status_code == missing.status_code == 404
    assert other.data == missing.data
    assert get_rows() == before


# 9223372036854775807 is the largest integer SQLite can store
@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize(
    "bad_id", [0, 999, 9223372036854775807, 9223372036854775808, 10**30]
)
def test_missing_or_huge_id_is_not_found(client, expense_id, method, bad_id):
    before = get_rows()
    assert client.open(delete_url(bad_id), method=method).status_code == 404
    assert get_rows() == before


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize("bad_id", ["abc", "-1", "1 OR 1=1"])
def test_non_integer_id_is_not_found(client, expense_id, method, bad_id):
    before = get_rows()
    assert client.open(delete_url(bad_id), method=method).status_code == 404
    assert get_rows() == before


# --- Confirmation page ---


def test_confirmation_page_shows_the_expense_details(client, expense_id):
    response = client.get(delete_url(expense_id))
    page = Page(response)
    assert response.status_code == 200
    assert "Delete expense" in page.title
    assert page.heading.strip() == "Delete expense"
    assert "This cannot be undone" in page.text
    for detail in ["₹1,250.50", "Food", "April 10, 2026", "Team lunch"]:
        assert detail in page.text
    assert "secret-hash-value" not in response.get_data(as_text=True)


@pytest.mark.parametrize("description", [None, ""])
def test_empty_description_is_shown_as_a_dash(client, user_id, description):
    expense_id = db.create_expense(user_id, 5, "Food", "2026-04-10", description)
    page = Page(client.get(delete_url(expense_id)))
    assert "—" in page.text
    assert "None" not in page.text


def test_confirmation_form_posts_to_this_expenses_delete_url(
    client, user_id, expense_id
):
    db.create_expense(user_id, 7, "Bills", "2026-04-11", "Another one")
    page = Page(client.get(delete_url(expense_id)))
    forms = [f for f in page.forms if f.get("action") == delete_url(expense_id)]
    assert len(forms) == 1
    assert forms[0]["method"].upper() == "POST"
    assert "Delete expense" in forms[0]["text"]


def test_opening_and_cancelling_deletes_nothing(client, expense_id):
    before = get_rows()
    page = Page(client.get(delete_url(expense_id)))
    cancel = [link for link in page.links if link["text"].strip() == "Cancel"]
    assert [link["href"] for link in cancel] == ["/profile"]
    profile = Page(client.get(cancel[0]["href"]))
    assert "Team lunch" in profile.text
    assert SUCCESS not in profile.text
    assert get_rows() == before


@pytest.mark.parametrize("method", ["HEAD", "PUT", "PATCH", "DELETE"])
def test_only_post_can_delete(client, expense_id, method):
    before = get_rows()
    response = client.open(delete_url(expense_id), method=method)
    # HEAD is a GET without the page body, so it is allowed
    assert response.status_code == (200 if method == "HEAD" else 405)
    assert get_rows() == before


# --- Deleting ---


def test_confirming_removes_only_that_expense(client, user_id, expense_id):
    other_id = add_user("Ravi", "ravi@example.com")
    # Same details as the deleted expense, so only the ID tells them apart
    twin = (1250.5, "Food", "2026-04-10", "Team lunch")
    db.create_expense(user_id, *twin)
    db.create_expense(other_id, *twin)
    users = get_rows("users")
    kept = [row for row in get_rows() if row["id"] != expense_id]

    response = client.post(delete_url(expense_id))

    assert response.status_code == 302
    assert response.location == "/profile"
    assert len(kept) == 2
    assert get_rows() == kept
    assert get_rows("users") == users


def test_success_message_is_shown_once(client, expense_id):
    response = client.post(delete_url(expense_id), follow_redirects=True)
    assert response.request.path == "/profile"
    assert SUCCESS in Page(response).text
    assert SUCCESS not in Page(client.get("/profile")).text


def test_id_and_user_id_in_the_form_are_ignored(client, user_id, expense_id):
    other_id = add_user("Ravi", "ravi@example.com")
    other_expense = db.create_expense(other_id, 8, "Food", "2026-04-10", "Private")
    form = {"id": other_expense, "user_id": other_id}
    response = client.post(delete_url(expense_id), data=form)
    assert response.status_code == 302
    assert [row["id"] for row in get_rows()] == [other_expense]


def test_form_user_id_does_not_give_access_to_other_users(client, user_id, expense_id):
    other_id = add_user("Ravi", "ravi@example.com")
    other_expense = db.create_expense(other_id, 8, "Food", "2026-04-10", "Private")
    before = get_rows()
    form = {"id": expense_id, "user_id": other_id}
    response = client.post(delete_url(other_expense), data=form)
    assert response.status_code == 404
    assert get_rows() == before


def test_deleting_twice_is_not_found_the_second_time(client, user_id, expense_id):
    db.create_expense(user_id, 7, "Bills", "2026-04-11", "Keep me")
    assert client.post(delete_url(expense_id)).status_code == 302
    client.get("/profile")  # shows, and so clears, the first success message
    before = get_rows()

    assert client.post(delete_url(expense_id)).status_code == 404
    assert client.get(delete_url(expense_id)).status_code == 404
    assert get_rows() == before
    assert SUCCESS not in Page(client.get("/profile")).text


@pytest.mark.parametrize(
    "description", ["'; DROP TABLE expenses; --", "x" * 5000, "Café ☕ दोपहर"]
)
def test_unusual_descriptions_are_shown_and_deleted(client, user_id, description):
    expense_id = db.create_expense(user_id, 5, "Food", "2026-04-10", description)
    kept = db.create_expense(user_id, 7, "Bills", "2026-04-11", "Keep me")
    assert description in Page(client.get(delete_url(expense_id))).text
    assert client.post(delete_url(expense_id)).status_code == 302
    assert [row["id"] for row in get_rows()] == [kept]


# --- delete_expense() helper ---


def test_helper_returns_true_only_when_a_row_was_deleted(expense_id, user_id):
    assert db.delete_expense(expense_id, user_id) is True
    assert get_rows() == []
    assert db.delete_expense(expense_id, user_id) is False


def test_helper_does_not_delete_another_users_expense(expense_id):
    other_id = add_user("Ravi", "ravi@example.com")
    before = get_rows()
    assert db.delete_expense(expense_id, other_id) is False
    assert get_rows() == before


# --- Profile page ---


def test_profile_no_longer_includes_the_expense(client, user_id):
    # Dated today so that the current month's total is covered too
    today = date.today().isoformat()
    expense_id = db.create_expense(user_id, 250.5, "Food", today, "Team lunch")
    db.create_expense(user_id, 100, "Bills", today, "Water bill")
    before = Page(client.get("/profile")).text
    for shown in ["₹350.50 this month", "₹250.50", "Food", "Team lunch"]:
        assert shown in before

    client.post(delete_url(expense_id))

    after = Page(client.get("/profile")).text
    for removed in ["₹350.50", "₹250.50", "Food", "Team lunch"]:
        assert removed not in after
    for kept in ["₹100 this month", "Bills", "Water bill"]:
        assert kept in after


def test_deleting_the_only_expense_leaves_an_empty_profile(client, expense_id):
    response = client.post(delete_url(expense_id), follow_redirects=True)
    page = Page(response)
    assert response.status_code == 200
    assert "No expenses yet" in page.text
    assert page.expense_links("delete") == []


@pytest.mark.parametrize(
    "query, expected_days",
    [("", [4, 3, 2, 1]), ("?start_date=2026-04-02&end_date=2026-04-03", [3, 2])],
)
def test_every_row_has_an_edit_link_then_a_delete_link(
    client, user_id, query, expected_days
):
    ids = {
        day: db.create_expense(user_id, day, "Food", f"2026-04-0{day}", f"Day {day}")
        for day in [1, 2, 3, 4]
    }
    page = Page(client.get(f"/profile{query}"))
    row_links = [
        link["href"]
        for link in page.links
        if link.get("href", "").endswith(("/edit", "/delete"))
    ]
    expected = []
    for day in expected_days:
        expected += [f"/expenses/{ids[day]}/edit", f"/expenses/{ids[day]}/delete"]
    assert row_links == expected
    for link in page.expense_links("delete"):
        assert link["text"].strip() == "Delete"
        assert client.get(link["href"]).status_code == 200


def test_delete_link_label_names_the_expense(client, user_id):
    db.create_expense(user_id, 5, "Food", "2026-05-28", "Lunch at cafe")
    page = Page(client.get("/profile"))
    labels = [link["aria-label"] for link in page.expense_links("delete")]
    assert labels == ["Delete Lunch at cafe, May 28, 2026"]


def test_profile_does_not_submit_a_delete_directly(client, expense_id):
    page = Page(client.get("/profile"))
    assert len(page.expense_links("delete")) == 1
    assert [f for f in page.forms if "delete" in (f.get("action") or "")] == []


# --- Escaping ---


def test_html_in_description_is_text_on_the_confirmation_page(client, user_id):
    expense_id = db.create_expense(user_id, 5, "Food", "2026-04-10", ATTACK)
    response = client.get(delete_url(expense_id))
    page = Page(response)
    assert ATTACK in page.text
    assert "alert(" not in page.script_text
    assert "<script>alert(" not in response.get_data(as_text=True)


def test_html_in_description_is_text_in_the_delete_link_label(client, user_id):
    db.create_expense(user_id, 5, "Food", "2026-04-10", ATTACK)
    response = client.get("/profile")
    (link,) = Page(response).expense_links("delete")
    assert link["aria-label"] == f"Delete {ATTACK}, April 10, 2026"
    assert "<script>alert(" not in response.get_data(as_text=True)


# --- Existing pages ---


def test_add_and_edit_pages_still_work(client, user_id, expense_id):
    form = {
        "amount": "20.00",
        "category": "Bills",
        "date": "2026-04-12",
        "description": "Water bill",
    }
    assert client.get("/expenses/add").status_code == 200
    assert client.get(f"/expenses/{expense_id}/edit").status_code == 200
    assert client.post("/expenses/add", data=form).location == "/profile"
    form["description"] = "Changed"
    response = client.post(f"/expenses/{expense_id}/edit", data=form)
    assert response.location == "/profile"
    assert [row["description"] for row in get_rows()] == ["Changed", "Water bill"]
