"""Tests for Step 06: the date filter on the profile page.

Expected values come from .claude/specs/06-date-filter-for-profile-page.md.
"""
import html
import re
from contextlib import closing
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
from flask import template_rendered

import app as app_module
import database.db as db

INVALID_DATE = "Please enter valid dates."
REVERSED_RANGE = "Start date must be on or before end date."
APRIL = {"start_date": "2026-04-01", "end_date": "2026-04-15"}


# ---------------------------------------------------------------- helpers

def add_user(name="Asha", email="asha@example.com"):
    with closing(db.get_db()) as conn:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, "secret-hash"),
        )
        conn.commit()
        return cursor.lastrowid


def add_expense(user_id, amount, day, category="Food", description="Lunch"):
    with closing(db.get_db()) as conn:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, day, description),
        )
        conn.commit()


def all_rows():
    """Every row of both tables, to check that nothing was changed."""
    with closing(db.get_db()) as conn:
        users = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
        expenses = conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()
    return [tuple(row) for row in users], [tuple(row) for row in expenses]


def log_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def get_profile(client, **params):
    """Return the page body and the variables passed to profile.html."""
    contexts = []

    def record(sender, template, context, **extra):
        contexts.append(context)

    with template_rendered.connected_to(record, client.application):
        response = client.get("/profile", query_string=params)
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    page = re.sub(r"<(style|script)\b.*?</\1>", "", page, flags=re.DOTALL)
    return page, contexts[0]


def visible_text(page):
    """The page text without tags, with whitespace collapsed."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def descriptions(context):
    return [item["description"] for item in context["transactions"]]


def date_input(page, name):
    """The <input type="date"> tag with the given name."""
    for tag in re.findall(r"<input\b[^>]*>", page):
        if 'type="date"' in tag and f'name="{name}"' in tag:
            return tag
    pytest.fail(f"No date input named {name}")


def input_value(page, name):
    match = re.search(r'\bvalue="([^"]*)"', date_input(page, name))
    return match.group(1) if match else ""


def has_clear_link(page):
    links = re.findall(r"<a\b([^>]*)>(.*?)</a>", page, flags=re.DOTALL)
    return any(
        'href="/profile"' in attributes and visible_text(body) == "Clear"
        for attributes, body in links
    )


def filter_on(today, start="", end=""):
    """Build date_filter as if today were a fixed date."""
    with app_module.app.test_request_context("/profile"):
        return app_module.build_date_filter(start, end, today)


def selected_names(date_filter):
    return [p["name"] for p in date_filter["presets"] if p["is_selected"]]


@pytest.fixture
def user_id(client):
    """A logged-in user with no expenses."""
    new_id = add_user()
    log_in(client, new_id)
    return new_id


# ------------------------------------------------------- unfiltered page

@pytest.mark.parametrize("params", [{}, {"start_date": "", "end_date": ""}])
def test_missing_or_blank_dates_show_all_time_view(client, user_id, params):
    for day in range(1, 7):
        add_expense(user_id, 100, f"2020-01-0{day}", description=f"Item {day}")

    page, context = get_profile(client, **params)
    text = visible_text(page)

    assert context["summary"]["total_spent"] == 600
    assert context["summary"]["transaction_count"] == 6
    assert descriptions(context) == [f"Item {n}" for n in (6, 5, 4, 3, 2)]
    assert "Recent Transactions" in text
    assert "₹0 this month" in text
    date_filter = context["date_filter"]
    assert date_filter["start_date"] == ""
    assert date_filter["end_date"] == ""
    assert date_filter["is_active"] is False
    assert date_filter["label"] == "All time"
    assert date_filter["error"] is None
    assert selected_names(date_filter) == ["All time"]
    assert not has_clear_link(page)


# ---------------------------------------------------------- valid ranges

def test_range_updates_every_section(client, user_id):
    add_expense(user_id, 300, "2026-04-05", "Transport", "Train")
    add_expense(user_id, 100, "2026-04-10", "Food", "Dinner")
    add_expense(user_id, 9000, "2026-05-20", "Bills", "Rent")

    page, context = get_profile(client, **APRIL)
    text = visible_text(page)

    summary = context["summary"]
    assert summary["total_spent"] == 400
    assert summary["transaction_count"] == 2
    assert summary["top_category"] == "Transport"
    assert summary["top_category_total"] == 300
    assert descriptions(context) == ["Dinner", "Train"]
    shares = [(c["name"], c["total"], c["percent"]) for c in context["categories"]]
    assert shares == [("Transport", 300, 75), ("Food", 100, 25)]
    assert "₹400" in text
    assert "75%" in text
    assert "25%" in text
    assert "Rent" not in text
    assert "₹9,000" not in text


@pytest.mark.parametrize(
    "params, expected, label",
    [
        (APRIL, ["End", "Start"], "Apr 1, 2026 – Apr 15, 2026"),
        ({"start_date": "2026-04-01"}, ["After", "End", "Start"], "From Apr 1, 2026"),
        ({"end_date": "2026-04-15"}, ["End", "Start", "Before"], "Up to Apr 15, 2026"),
        (
            {"start_date": "2026-04-01", "end_date": "2026-04-01"},
            ["Start"],
            "Apr 1, 2026 – Apr 1, 2026",
        ),
    ],
    ids=["both", "start-only", "end-only", "single-day"],
)
def test_range_is_inclusive_and_labelled(client, user_id, params, expected, label):
    add_expense(user_id, 10, "2026-03-31", description="Before")
    add_expense(user_id, 10, "2026-04-01", description="Start")
    add_expense(user_id, 10, "2026-04-15", description="End")
    add_expense(user_id, 10, "2026-04-16", description="After")

    page, context = get_profile(client, **params)

    assert descriptions(context) == expected
    assert context["summary"]["transaction_count"] == len(expected)
    assert context["summary"]["total_spent"] == 10 * len(expected)
    assert context["date_filter"]["is_active"] is True
    assert context["date_filter"]["error"] is None
    assert context["date_filter"]["label"] == label
    # Shown under both Total Spent and Transactions.
    assert visible_text(page).count(label) >= 2


def test_one_blank_date_is_an_open_ended_range(client, user_id):
    add_expense(user_id, 10, "2026-03-31", description="Before")
    add_expense(user_id, 10, "2026-04-20", description="Later")

    _, context = get_profile(client, start_date="2026-04-01", end_date="")

    assert descriptions(context) == ["Later"]
    assert context["date_filter"]["end_date"] == ""


def test_short_dates_are_normalized(client, user_id):
    add_expense(user_id, 10, "2026-04-01", description="Start")
    add_expense(user_id, 10, "2026-04-09", description="End")
    add_expense(user_id, 10, "2026-04-10", description="After")

    page, context = get_profile(client, start_date="2026-4-1", end_date="2026-4-9")

    assert descriptions(context) == ["End", "Start"]
    assert context["date_filter"]["start_date"] == "2026-04-01"
    assert context["date_filter"]["end_date"] == "2026-04-09"
    assert input_value(page, "start_date") == "2026-04-01"


def test_filtered_view_lists_more_than_five_newest_first(client, user_id):
    for number in range(1, 9):
        # Items 7 and 8 share a date, so the later ID comes first.
        add_expense(user_id, 10, f"2026-04-0{min(number, 7)}", description=f"Item {number}")

    page, context = get_profile(client, **APRIL)
    text = visible_text(page)

    assert descriptions(context) == [f"Item {n}" for n in range(8, 0, -1)]
    assert context["summary"]["transaction_count"] == 8
    assert all(f"Item {n}" in text for n in range(1, 9))


def test_filtered_view_changes_heading_and_hides_month_total(client, user_id):
    add_expense(user_id, 10, "2026-04-05")

    page, _ = get_profile(client, **APRIL)

    assert "Recent Transactions" not in visible_text(page)
    assert re.search(r"<h[1-6][^>]*>\s*Transactions\s*</h[1-6]>", page)
    assert not re.search(r"₹[\d,.]+ this month", visible_text(page))


def test_extreme_dates_are_accepted(client, user_id):
    add_expense(user_id, 10, "2026-04-05", description="Lunch")

    _, context = get_profile(client, start_date="0001-01-01", end_date="9999-12-31")

    assert context["date_filter"]["is_active"] is True
    assert descriptions(context) == ["Lunch"]


# ---------------------------------------------------------- empty states

def test_range_without_expenses_shows_period_empty_state(client, user_id):
    add_expense(user_id, 500, "2026-05-20")

    page, context = get_profile(client, **APRIL)
    text = visible_text(page)

    assert context["summary"]["total_spent"] == 0
    assert context["summary"]["transaction_count"] == 0
    assert "₹0" in text
    assert text.count("No expenses in this period") == 2
    assert "No expenses yet" not in text


def test_unfiltered_page_keeps_original_empty_state(client, user_id):
    page, _ = get_profile(client)
    text = visible_text(page)

    assert "No expenses yet" in text
    assert "No expenses in this period" not in text


def test_range_with_zero_amounts_does_not_crash(client, user_id):
    add_expense(user_id, 0, "2026-04-05", description="Free sample")

    _, context = get_profile(client, **APRIL)

    assert context["summary"]["total_spent"] == 0
    assert descriptions(context) == ["Free sample"]


# --------------------------------------------------------- invalid input

@pytest.mark.parametrize(
    "params, message",
    [
        ({"start_date": "abc"}, INVALID_DATE),
        ({"end_date": "2026-02-30"}, INVALID_DATE),
        ({"start_date": "2026-02-29"}, INVALID_DATE),
        ({"start_date": "15-04-2026"}, INVALID_DATE),
        ({"start_date": "2026-04-01", "end_date": "abc"}, INVALID_DATE),
        ({"start_date": "abc", "end_date": "2026-04-15"}, INVALID_DATE),
        ({"start_date": "2026-04-01\0"}, INVALID_DATE),
        ({"end_date": "9" * 5000}, INVALID_DATE),
        ({"start_date": "' OR 1=1; DROP TABLE expenses; --"}, INVALID_DATE),
        ({"start_date": "2026-04-15", "end_date": "2026-04-01"}, REVERSED_RANGE),
    ],
    ids=[
        "text", "feb-30", "not-leap-year", "wrong-order", "bad-end", "bad-start",
        "null-byte", "very-long", "sql-injection", "reversed",
    ],
)
def test_invalid_input_shows_error_with_all_time_data(client, user_id, params, message):
    add_expense(user_id, 100, "2026-01-10", description="Old")
    add_expense(user_id, 200, "2026-06-10", description="New")
    before = all_rows()

    page, context = get_profile(client, **params)

    date_filter = context["date_filter"]
    assert date_filter["error"] == message
    assert date_filter["is_active"] is False
    assert date_filter["label"] == "All time"
    assert date_filter["start_date"] == ""
    assert date_filter["end_date"] == ""
    assert selected_names(date_filter) == []
    assert re.search(r'role="alert"[^>]*>\s*' + re.escape(message), page)
    assert context["summary"]["total_spent"] == 300
    assert descriptions(context) == ["New", "Old"]
    assert "Recent Transactions" in visible_text(page)
    assert all_rows() == before


def test_valid_page_has_no_alert(client, user_id):
    page, _ = get_profile(client, **APRIL)
    assert 'role="alert"' not in page


def test_invalid_input_is_not_repeated_on_the_page(client, user_id):
    page, _ = get_profile(client, start_date='"><b>zzbad</b>', end_date="zzworse")

    assert "zzbad" not in page
    assert "zzworse" not in page


# ------------------------------------------------------------ filter bar

def test_filter_form_works_without_javascript(client, user_id):
    page, _ = get_profile(client)

    forms = re.findall(r"<form\b([^>]*)>(.*?)</form>", page, flags=re.DOTALL)
    attributes, body = next(form for form in forms if 'type="date"' in form[1])

    # GET is also the default when a form has no method.
    method = re.search(r'method="(\w+)"', attributes)
    assert method is None or method.group(1).upper() == "GET"
    assert date_input(body, "start_date")
    assert date_input(body, "end_date")
    assert re.search(r"<(button|input)\b[^>]*>\s*Apply|value=\"Apply\"", body)


@pytest.mark.parametrize("name", ["start_date", "end_date"])
def test_date_inputs_have_labels(client, user_id, name):
    page, _ = get_profile(client)

    tag = date_input(page, name)
    input_id = re.search(r'\bid="([^"]+)"', tag)
    labels = re.findall(r"<label\b[^>]*>.*?</label>", page, flags=re.DOTALL)

    assert any(
        tag in label or (input_id and f'for="{input_id.group(1)}"' in label)
        for label in labels
    )


def test_filter_bar_is_between_user_card_and_summary(client, user_id):
    page, _ = get_profile(client)

    first_input = page.index(date_input(page, "start_date"))
    assert page.index("asha@example.com") < first_input < page.index("Total Spent")


def test_active_filter_fills_inputs_and_shows_clear(client, user_id):
    page, _ = get_profile(client, **APRIL)

    assert input_value(page, "start_date") == "2026-04-01"
    assert input_value(page, "end_date") == "2026-04-15"
    assert has_clear_link(page)


# --------------------------------------------------------- quick filters

@pytest.mark.parametrize(
    "today, month, last_30, last_90",
    [
        (
            date(2026, 3, 1),
            ("2026-03-01", "2026-03-31"),
            ("2026-01-31", "2026-03-01"),
            ("2025-12-02", "2026-03-01"),
        ),
        (
            date(2024, 2, 29),
            ("2024-02-01", "2024-02-29"),
            ("2024-01-31", "2024-02-29"),
            ("2023-12-02", "2024-02-29"),
        ),
        (
            date(2026, 12, 31),
            ("2026-12-01", "2026-12-31"),
            ("2026-12-02", "2026-12-31"),
            ("2026-10-03", "2026-12-31"),
        ),
    ],
    ids=["across-year", "leap-day", "december"],
)
def test_preset_links_have_correct_dates(app, today, month, last_30, last_90):
    links = {}
    for preset in filter_on(today)["presets"]:
        url = urlsplit(preset["url"])
        query = parse_qs(url.query)
        assert url.path == "/profile"
        links[preset["name"]] = (
            query.get("start_date", [""])[0],
            query.get("end_date", [""])[0],
        )

    assert links == {
        "All time": ("", ""),
        "This month": month,
        "Last 30 days": last_30,
        "Last 90 days": last_90,
    }


@pytest.mark.parametrize(
    "start, end, expected",
    [
        ("", "", ["All time"]),
        ("2026-05-01", "2026-05-31", ["This month"]),
        ("2026-04-16", "2026-05-15", ["Last 30 days"]),
        ("2026-02-15", "2026-05-15", ["Last 90 days"]),
        ("2026-05-02", "2026-05-31", []),
        ("2026-05-01", "", []),
        ("abc", "", []),
        ("2026-05-31", "2026-05-01", []),
    ],
)
def test_preset_is_selected_only_when_dates_match(app, start, end, expected):
    date_filter = filter_on(date(2026, 5, 15), start, end)
    assert selected_names(date_filter) == expected


def test_page_links_to_every_preset(client, user_id):
    page, context = get_profile(client)

    links = {
        visible_text(body): html.unescape(href)
        for href, body in re.findall(
            r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', page, flags=re.DOTALL
        )
    }
    presets = context["date_filter"]["presets"]
    assert len(presets) == 4
    for preset in presets:
        assert links[preset["name"]] == preset["url"]


def test_following_a_preset_link_applies_its_dates(client, user_id):
    _, context = get_profile(client)

    for preset in context["date_filter"]["presets"]:
        query = parse_qs(urlsplit(preset["url"]).query)
        params = {name: values[0] for name, values in query.items()}
        _, filtered = get_profile(client, **params)
        date_filter = filtered["date_filter"]
        assert date_filter["start_date"] == params.get("start_date", "")
        assert date_filter["end_date"] == params.get("end_date", "")
        assert date_filter["error"] is None


# ------------------------------------------------------ database helpers

def test_helpers_accept_optional_dates_last(app):
    user_id = add_user()
    for day in range(1, 8):
        add_expense(user_id, 10, f"2026-04-0{day}", category=f"Category {day}")

    assert len(db.get_recent_expenses(user_id)) == 5
    assert len(db.get_recent_expenses(user_id, 2)) == 2
    assert len(db.get_recent_expenses(user_id, limit=None)) == 7
    assert len(db.get_recent_expenses(user_id, None, "2026-04-02", "2026-04-04")) == 3
    assert len(db.get_category_totals(user_id)) == 7
    assert len(db.get_category_totals(user_id, "2026-04-06")) == 2
    assert len(db.get_category_totals(user_id, None, "2026-04-03")) == 3


# ------------------------------------------- access control and safety

@pytest.mark.parametrize(
    "query", ["", "?start_date=2026-04-01&end_date=2026-04-15", "?start_date=abc"]
)
def test_logged_out_user_is_redirected(client, query):
    response = client.get("/profile" + query)

    assert response.status_code == 302
    assert urlsplit(response.location).path == "/login"


@pytest.mark.parametrize("query", ["?start_date=2026-04-01", "?start_date=abc"])
def test_deleted_user_is_logged_out_before_filtering(client, query):
    log_in(client, 999)

    response = client.get("/profile" + query)

    assert response.status_code == 302
    assert urlsplit(response.location).path == "/login"
    with client.session_transaction() as session:
        assert "user_id" not in session


def test_filtered_page_shows_only_own_expenses(client, user_id):
    other_id = add_user("Ravi", "ravi@example.com")
    add_expense(user_id, 100, "2026-04-05", "Food", "My lunch")
    add_expense(other_id, 7777, "2026-04-05", "Health", "Private visit")

    # A user ID in the URL must be ignored.
    page, context = get_profile(client, user_id=other_id, **APRIL)

    assert context["summary"]["total_spent"] == 100
    assert descriptions(context) == ["My lunch"]
    assert [c["name"] for c in context["categories"]] == ["Food"]
    assert "Private visit" not in page
    assert "7,777" not in page


def test_filtered_page_escapes_text_and_hides_password_hash(client, user_id):
    add_expense(user_id, 10, "2026-04-05", description="<b>bold</b>")

    page, _ = get_profile(client, **APRIL)

    assert "<b>bold</b>" not in page
    assert "&lt;b&gt;bold&lt;/b&gt;" in page
    assert "secret-hash" not in page


def test_viewing_and_filtering_do_not_change_data(client, user_id):
    add_expense(user_id, 100, "2026-04-05")
    add_expense(user_id, 200, "2026-06-05")
    before = all_rows()

    get_profile(client)
    get_profile(client, **APRIL)
    get_profile(client, start_date="2026-04-01")
    get_profile(client, end_date="2026-04-15")

    assert all_rows() == before


def test_clearing_the_filter_returns_to_all_time_data(client, user_id):
    add_expense(user_id, 100, "2026-04-05")
    add_expense(user_id, 200, "2026-06-05")

    _, filtered = get_profile(client, **APRIL)
    _, cleared = get_profile(client)

    assert filtered["summary"]["total_spent"] == 100
    assert cleared["summary"]["total_spent"] == 300
