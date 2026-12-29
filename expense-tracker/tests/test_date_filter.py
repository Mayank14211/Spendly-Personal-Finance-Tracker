import re
from datetime import date

import pytest

import database.db as db
from app import build_date_filter, build_date_label, build_presets, build_summary, parse_date

APRIL = "start_date=2026-04-01&end_date=2026-04-30"


def add_user(name="Asha", email="asha@example.com"):
    return db.create_user(name, email, "secret-hash-value")


def add_expense(user_id, amount, date, category="Food", description="Lunch"):
    conn = db.get_db()
    conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, date, description)
    )
    conn.commit()
    conn.close()


def get_profile(client, user_id, query=""):
    with client.session_transaction() as session:
        session["user_id"] = user_id
    response = client.get(f"/profile?{query}")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def stat_values(page):
    """Return the text of the three summary cards' main numbers."""
    return re.findall(r'class="stat-value">([^<]*)<', page)


def selected_presets(page):
    return re.findall(r'aria-current="true">([^<]*)<', page)


# --- Queries ---

@pytest.mark.parametrize("start, end, expected", [
    (None, None, [16, 8, 4, 2, 1]),
    ("2026-04-01", "2026-04-30", [8, 4, 2]),  # both boundary days included
    ("2026-04-15", None, [16, 8, 4]),
    (None, "2026-04-15", [4, 2, 1]),
    ("2026-06-01", "2026-06-30", []),
])
def test_queries_apply_date_range(app, start, end, expected):
    user_id = add_user()
    days = ["2026-03-31", "2026-04-01", "2026-04-15", "2026-04-30", "2026-05-01"]
    for amount, day in zip([1, 2, 4, 8, 16], days):
        add_expense(user_id, amount, day)

    rows = db.get_recent_expenses(user_id, start_date=start, end_date=end)
    summary = db.get_expense_summary(user_id, "2026-04", start, end)
    totals = db.get_category_totals(user_id, start, end)

    assert [row["amount"] for row in rows] == expected
    assert summary["total_spent"] == sum(expected)
    assert summary["transaction_count"] == len(expected)
    assert sum(row["total"] for row in totals) == sum(expected)


def test_limit_none_returns_everything(app):
    user_id = add_user()
    for _ in range(8):
        add_expense(user_id, 1, "2026-04-01")
    assert len(db.get_recent_expenses(user_id)) == 5
    assert len(db.get_recent_expenses(user_id, limit=None)) == 8


# --- Helpers ---

def test_parse_date():
    assert parse_date("  ") is None
    assert parse_date("2026-4-1") == "2026-04-01"
    with pytest.raises(ValueError):
        parse_date("2026-02-30")


@pytest.mark.parametrize("start, end, label", [
    (None, None, "All time"),
    ("2026-04-01", "2026-04-15", "Apr 1, 2026 – Apr 15, 2026"),
    ("2026-04-01", None, "From Apr 1, 2026"),
    (None, "2026-04-15", "Up to Apr 15, 2026"),
])
def test_date_label(start, end, label):
    assert build_date_label(start, end) == label


def test_preset_ranges_in_leap_year(app):
    with app.test_request_context():
        presets = build_presets(date(2028, 2, 10), "2028-02-01", "2028-02-29")

    assert [(p["name"], p["url"]) for p in presets] == [
        ("All time", "/profile"),
        ("This month", "/profile?start_date=2028-02-01&end_date=2028-02-29"),
        ("Last 30 days", "/profile?start_date=2028-01-12&end_date=2028-02-10"),
        ("Last 90 days", "/profile?start_date=2027-11-13&end_date=2028-02-10"),
    ]
    assert [p["name"] for p in presets if p["is_selected"]] == ["This month"]


def test_error_selects_no_preset(app):
    with app.test_request_context():
        date_filter = build_date_filter("abc", "", date(2026, 4, 10))
    assert date_filter["error"] == "Please enter valid dates."
    assert not date_filter["is_active"]
    assert not any(p["is_selected"] for p in date_filter["presets"])


def test_month_total_uses_given_date(app):
    user_id = add_user()
    add_expense(user_id, 30, "2026-04-30")
    add_expense(user_id, 70, "2026-05-01")
    totals = db.get_category_totals(user_id)

    assert build_summary(user_id, totals, today=date(2026, 4, 30))["month_spent"] == 30
    assert build_summary(user_id, totals, today=date(2026, 5, 1))["month_spent"] == 70


# --- Page ---

def test_filter_updates_every_section(client):
    user_id = add_user()
    add_expense(user_id, 900, "2026-03-10", "Bills", "March rent")
    add_expense(user_id, 75, "2026-04-10", "Food", "April dinner")
    add_expense(user_id, 25, "2026-04-11", "Transport", "April taxi")

    page = get_profile(client, user_id, APRIL)

    assert stat_values(page) == ["₹100", "2", "Food"]
    assert "April dinner" in page and "April taxi" in page
    assert "March rent" not in page
    assert re.findall(r'class="category-name">([^<]*)<', page) == ["Food", "Transport"]
    assert "75%" in page and "25%" in page
    assert page.count("Apr 1, 2026 – Apr 30, 2026") == 2
    assert "this month" not in page
    assert 'name="start_date" class="form-input" value="2026-04-01"' in page
    assert 'name="end_date" class="form-input" value="2026-04-30"' in page
    assert ">Clear</a>" in page


def test_only_filtered_view_lists_more_than_five(client):
    user_id = add_user()
    for day in range(1, 8):
        add_expense(user_id, day, f"2026-04-0{day}")

    filtered = get_profile(client, user_id, APRIL)
    assert filtered.count('class="badge ') == 7
    assert ">Transactions</h2>" in filtered

    unfiltered = get_profile(client, user_id, "start_date=&end_date=")
    assert unfiltered.count('class="badge ') == 5
    assert ">Recent Transactions</h2>" in unfiltered
    assert ">Clear</a>" not in unfiltered
    assert selected_presets(unfiltered) == ["All time"]


@pytest.mark.parametrize("query, message", [
    ("start_date=abc", "Please enter valid dates."),
    ("end_date=2026-02-30", "Please enter valid dates."),
    ("start_date=2026-04-01&end_date=abc", "Please enter valid dates."),
    ("start_date=2026-04-30&end_date=2026-04-01", "Start date must be on or before end date."),
])
def test_invalid_dates_show_error_and_all_time_data(client, query, message):
    user_id = add_user()
    add_expense(user_id, 40, "2020-01-01")

    page = get_profile(client, user_id, query)

    assert message in page and 'role="alert"' in page
    assert stat_values(page) == ["₹40", "1", "Food"]
    assert selected_presets(page) == []
    for value in ("abc", "2026-02-30", "2026-04-30"):
        assert f'value="{value}"' not in page


def test_invalid_input_is_not_echoed(client):
    page = get_profile(client, add_user(), "start_date=<script>evil</script>")
    assert "evil" not in page


def test_range_without_expenses(client):
    user_id = add_user()
    add_expense(user_id, 40, "2020-01-01")

    page = get_profile(client, user_id, APRIL)

    assert stat_values(page) == ["₹0", "0", "—"]
    assert page.count("No expenses in this period") == 2
    assert "No expenses yet" not in page


def test_filter_only_shows_own_expenses(client):
    first = add_user()
    second = add_user("Ravi", "ravi@example.com")
    add_expense(first, 111, "2026-04-10", description="First user lunch")
    add_expense(second, 222, "2026-04-10", description="Second user lunch")

    page = get_profile(client, first, f"{APRIL}&user_id={second}")

    assert "First user lunch" in page
    assert "Second user lunch" not in page and "₹222" not in page


def test_logged_out_user_is_redirected_with_dates(client):
    response = client.get(f"/profile?{APRIL}")
    assert response.status_code == 302
    assert response.location == "/login"
