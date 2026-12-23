from datetime import datetime

import pytest

import database.db as db
from app import build_categories, build_summary, build_transactions, format_date, format_inr

THIS_MONTH = datetime.now().strftime("%Y-%m")


def add_user(name="Asha", email="asha@example.com"):
    return db.create_user(name, email, "secret-hash-value")


def add_expense(user_id, amount, category="Food", date="2025-01-15", description="Lunch"):
    conn = db.get_db()
    conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, date, description)
    )
    conn.commit()
    conn.close()


def get_profile(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id
    response = client.get("/profile")
    assert response.status_code == 200
    return response.get_data(as_text=True)


@pytest.mark.parametrize("amount, expected", [
    (0, "₹0"), (1200, "₹1,200"), (25.5, "₹25.50"), (100.0, "₹100"), (1234567.89, "₹1,234,567.89"),
])
def test_format_inr(amount, expected):
    assert format_inr(amount) == expected


def test_format_date():
    assert format_date("2026-05-08") == "May 8, 2026"


def test_summary_matches_database(app):
    user_id = add_user()
    add_expense(user_id, 300, "Bills")
    add_expense(user_id, 100, "Food")
    add_expense(user_id, 50.5, "Food", f"{THIS_MONTH}-01")

    assert build_summary(user_id, db.get_category_totals(user_id)) == {
        "total_spent": 450.5,
        "month_spent": 50.5,
        "transaction_count": 3,
        "top_category": "Bills",
        "top_category_total": 300,
    }


def test_transactions_are_newest_first_and_limited_to_five(app):
    user_id = add_user()
    for day in (3, 1, 7, 5, 2, 6):
        add_expense(user_id, day, date=f"2025-01-0{day}")
    add_expense(user_id, 99, date="2025-01-07")  # same day, added later

    assert [tx["amount"] for tx in build_transactions(user_id)] == [99, 7, 6, 5, 3]


@pytest.mark.parametrize("description", [None, "", "   "])
def test_empty_description_becomes_dash(app, description):
    user_id = add_user()
    add_expense(user_id, 10, description=description)
    assert build_transactions(user_id)[0]["description"] == "—"


def test_category_percentages(app):
    user_id = add_user()
    add_expense(user_id, 25, "Food")
    add_expense(user_id, 75, "Bills")

    assert build_categories(db.get_category_totals(user_id)) == [
        {"name": "Bills", "total": 75, "percent": 75},
        {"name": "Food", "total": 25, "percent": 25},
    ]


def test_categories_handle_empty_and_zero_totals():
    assert build_categories([]) == []
    assert build_categories([{"category": "Food", "total": 0}])[0]["percent"] == 0


def test_profile_shows_real_data(client):
    user_id = add_user()
    add_expense(user_id, 1200, "Transport", "2026-05-28", "Train pass")
    conn = db.get_db()
    conn.execute("UPDATE users SET created_at = '2025-03-09 10:00:00' WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()

    page = get_profile(client, user_id)

    for text in ("Asha", "asha@example.com", "Member since March 2025", "₹1,200",
                 "Train pass", "May 28, 2026", "badge-transport", "100%"):
        assert text in page
    for old_text in ("42,500", "Super 1 Month", "Travel", "Grocery Store"):
        assert old_text not in page
    assert "secret-hash-value" not in page


def test_users_only_see_their_own_expenses(client):
    first = add_user()
    second = add_user("Ravi", "ravi@example.com")
    add_expense(first, 111, description="First user lunch")
    add_expense(second, 222, description="Second user lunch")

    first_page = get_profile(client, first)
    assert "First user lunch" in first_page and "₹111" in first_page
    assert "Second user lunch" not in first_page and "₹222" not in first_page

    second_page = get_profile(client, second)
    assert "Second user lunch" in second_page and "₹222" in second_page
    assert "First user lunch" not in second_page and "₹111" not in second_page


def test_profile_without_expenses(client):
    page = get_profile(client, add_user())
    assert page.count("No expenses yet") == 2
    assert "₹0" in page


def test_unknown_category_and_html_description(client):
    user_id = add_user()
    add_expense(user_id, 10, "Mystery", description="<script>alert(1)</script>")
    page = get_profile(client, user_id)
    assert "Mystery" in page and 'class="badge badge-other"' in page
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_logged_out_user_is_redirected(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.location == "/login"


def test_deleted_user_session_does_not_loop(client):
    with client.session_transaction() as session:
        session["user_id"] = 999
    response = client.get("/profile", follow_redirects=True)
    assert response.status_code == 200
    assert response.request.path == "/login"
    with client.session_transaction() as session:
        assert "user_id" not in session
