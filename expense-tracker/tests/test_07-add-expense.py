"""Tests for Step 07: Add Expense, based on .claude/specs/07-add-expense.md."""
from datetime import date, timedelta
from html.parser import HTMLParser

import pytest

import database.db as db

CATEGORIES = ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]

AMOUNT_ERROR = "Please enter an amount greater than 0."
MAX_ERROR = "Amount must be ₹10,000,000 or less."
DECIMALS_ERROR = "Amount can have at most 2 decimal places."
CATEGORY_ERROR = "Please choose a category."
DATE_ERROR = "Please enter a valid date."
FUTURE_ERROR = "Date cannot be in the future."
DESCRIPTION_ERROR = "Description must be 200 characters or less."

VOID_TAGS = {"area", "br", "col", "hr", "img", "input", "link", "meta", "source", "wbr"}


class Page(HTMLParser):
    """Collects every element of a page with its attributes and text."""

    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.open = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        parent = self.open[-1] if self.open else None
        element = {"tag": tag, "attrs": dict(attrs), "text": "", "parent": parent}
        self.elements.append(element)
        if tag not in VOID_TAGS:
            self.open.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.open.pop()

    def handle_endtag(self, tag):
        for index in range(len(self.open) - 1, -1, -1):
            if self.open[index]["tag"] == tag:
                del self.open[index:]
                return

    def handle_data(self, data):
        for element in self.open:
            element["text"] += data

    def find(self, tag=None, **attrs):
        return [
            e for e in self.elements
            if (tag is None or e["tag"] == tag)
            and all(e["attrs"].get(name) == value for name, value in attrs.items())
        ]

    def field(self, name):
        """The attributes of the one form field with this name."""
        fields = self.find(name=name)
        fields = [f for f in fields if f["tag"] in ("input", "select")]
        assert len(fields) == 1, f"expected one field named {name}"
        return fields[0]["attrs"]

    def value(self, name):
        return self.field(name).get("value") or ""

    def options(self):
        """The (value, label) pair of each category option."""
        return [
            (o["attrs"].get("value", o["text"].strip()), o["text"].strip())
            for o in self.find("option")
        ]

    def selected_category(self):
        """The category a browser would show: the selected option, or the first."""
        options = self.find("option")
        chosen = [o for o in options if "selected" in o["attrs"]] or options[:1]
        return chosen[-1]["attrs"].get("value", chosen[-1]["text"].strip())

    def texts(self, **attrs):
        return [e["text"].strip() for e in self.find(**attrs)]


def add_user(name="Asha", email="asha@example.com"):
    return db.create_user(name, email, "secret-hash-value")


def set_session(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


def login(client):
    """Create a user, log them in and return their ID."""
    user_id = add_user()
    set_session(client, user_id)
    return user_id


def login_deleted_user(client):
    user_id = login(client)
    conn = db.get_db()
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()


def saved_expenses():
    conn = db.get_db()
    rows = conn.execute("SELECT * FROM expenses ORDER BY id").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def form_data(**changes):
    """A valid form, with any fields replaced."""
    return {
        "amount": "250.50", "category": "Food", "date": "2025-01-15",
        "description": "Lunch", **changes,
    }


def post(client, **changes):
    return client.post("/expenses/add", data=form_data(**changes))


def get_page(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return Page(response.get_data(as_text=True))


def assert_rejected(response, error):
    """The form is shown again with exactly this error, and nothing is saved."""
    assert response.status_code == 200
    page = Page(response.get_data(as_text=True))
    assert page.texts(role="alert") == [error]
    assert saved_expenses() == []
    return page


# ---------------------------------------------------------------- #
# Access control                                                   #
# ---------------------------------------------------------------- #

@pytest.mark.parametrize("method", ["GET", "POST"])
def test_logged_out_user_is_redirected_and_nothing_is_saved(client, method):
    add_user()
    response = client.open("/expenses/add", method=method, data=form_data())
    assert response.status_code == 302
    assert response.location == "/login"
    assert saved_expenses() == []


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_deleted_user_session_is_cleared_and_redirected(client, method):
    login_deleted_user(client)
    response = client.open("/expenses/add", method=method, data=form_data())
    assert response.status_code == 302
    assert response.location == "/login"
    with client.session_transaction() as session:
        assert "user_id" not in session
    assert saved_expenses() == []


def test_login_check_runs_before_validation(client):
    response = client.post("/expenses/add", data={})
    assert response.status_code == 302
    assert response.location == "/login"


def test_submitted_user_id_is_ignored(client):
    other_id = add_user("Ravi", "ravi@example.com")
    user_id = login(client)
    response = client.post(
        f"/expenses/add?user_id={other_id}", data=form_data(user_id=str(other_id))
    )
    assert response.location == "/profile"
    assert [row["user_id"] for row in saved_expenses()] == [user_id]


def test_new_expense_is_not_shown_to_another_user(client):
    login(client)
    post(client, description="Private lunch")
    set_session(client, add_user("Ravi", "ravi@example.com"))
    html = client.get("/profile").get_data(as_text=True)
    assert "Private lunch" not in html
    assert "No expenses yet" in html


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_unsupported_methods_are_not_allowed(client, method):
    login(client)
    response = client.open("/expenses/add", method=method, data=form_data())
    assert response.status_code == 405
    assert saved_expenses() == []


# ---------------------------------------------------------------- #
# The form                                                         #
# ---------------------------------------------------------------- #

def test_new_form_has_todays_date_and_other_fields_empty(client):
    login(client)
    page = get_page(client, "/expenses/add")
    assert page.value("date") == date.today().isoformat()
    assert page.value("amount") == ""
    assert page.value("description") == ""
    assert page.selected_category() == ""
    assert page.texts(role="alert") == []


def test_dropdown_has_empty_option_then_all_categories(client):
    login(client)
    options = get_page(client, "/expenses/add").options()
    assert options == [("", "Choose a category")] + [(name, name) for name in CATEGORIES]


@pytest.mark.parametrize("name, expected", [
    ("amount", {"type": "number", "min": "0.01", "max": "10000000", "step": "0.01"}),
    ("date", {"type": "date"}),
    ("description", {"type": "text", "maxlength": "200"}),
])
def test_input_attributes(client, name, expected):
    login(client)
    field = get_page(client, "/expenses/add").field(name)
    assert {key: field.get(key) for key in expected} == expected


def test_date_input_does_not_allow_future_dates(client):
    login(client)
    field = get_page(client, "/expenses/add").field("date")
    assert field.get("max") == date.today().isoformat()


def test_only_description_is_optional(client):
    login(client)
    page = get_page(client, "/expenses/add")
    for name in ("amount", "category", "date"):
        assert "required" in page.field(name)
    assert "required" not in page.field("description")


@pytest.mark.parametrize("name, label", [
    ("amount", "Amount (₹)"), ("category", "Category"),
    ("date", "Date"), ("description", "Description"),
])
def test_each_field_has_a_label(client, name, label):
    login(client)
    page = get_page(client, "/expenses/add")
    labels = page.find("label", **{"for": page.field(name)["id"]})
    assert len(labels) == 1
    assert label in labels[0]["text"]


def test_description_label_says_optional(client):
    login(client)
    page = get_page(client, "/expenses/add")
    labels = page.find("label", **{"for": page.field("description")["id"]})
    assert "optional" in labels[0]["text"].lower()


def test_form_posts_to_add_expense_and_has_submit_and_cancel(client):
    login(client)
    page = get_page(client, "/expenses/add")
    forms = [f for f in page.find("form") if f["attrs"].get("method", "").upper() == "POST"]
    assert [f["attrs"].get("action") for f in forms] == ["/expenses/add"]
    assert "Add expense" in [b["text"].strip() for b in page.find("button")]
    assert "Cancel" in [a["text"].strip() for a in page.find("a", href="/profile")]


# ---------------------------------------------------------------- #
# Saving a valid expense                                           #
# ---------------------------------------------------------------- #

def test_valid_expense_is_saved_once_and_redirects_to_profile(client):
    user_id = login(client)
    response = post(client)
    assert response.status_code == 302
    assert response.location == "/profile"

    rows = saved_expenses()
    assert len(rows) == 1
    assert rows[0]["user_id"] == user_id
    assert rows[0]["amount"] == 250.5
    assert rows[0]["category"] == "Food"
    assert rows[0]["date"] == "2025-01-15"
    assert rows[0]["description"] == "Lunch"


def test_success_message_is_shown_on_profile(client):
    login(client)
    post(client)
    assert "Expense added." in get_page(client, "/profile").texts(role="status")


def test_success_message_shows_when_expense_is_not_in_recent_five(client):
    user_id = login(client)
    for day in range(1, 6):
        db.create_expense(user_id, 10, "Food", f"2025-02-0{day}", "Recent")
    post(client, date="2020-01-01", description="Old lunch")

    html = client.get("/profile").get_data(as_text=True)
    assert "Old lunch" not in html
    assert "Expense added." in Page(html).texts(role="status")


def test_refreshing_after_save_does_not_save_again(client):
    login(client)
    response = client.post("/expenses/add", data=form_data(), follow_redirects=True)
    # The browser ends on a GET page, so a refresh repeats only that GET.
    assert response.request.method == "GET"
    assert response.request.path == "/profile"
    client.get(response.request.path)
    assert len(saved_expenses()) == 1


def test_new_expense_is_included_in_profile(client):
    user_id = login(client)
    db.create_expense(user_id, 1000, "Bills", "2025-01-10", "Rent")
    post(client, amount="3000", category="Transport", date="2025-05-28", description="Train pass")

    html = client.get("/profile").get_data(as_text=True)
    assert "₹4,000" in html      # total: 1000 + 3000
    assert "Train pass" in html  # transactions
    assert "May 28, 2025" in html
    assert "₹3,000" in html      # breakdown and transaction amount
    assert "75%" in html         # 3000 / 4000


def test_expense_dated_today_counts_towards_this_month(client):
    login(client)
    post(client, amount="1200", date=date.today().isoformat())
    assert "₹1,200 this month" in client.get("/profile").get_data(as_text=True)


@pytest.mark.parametrize("category", CATEGORIES)
def test_every_category_is_accepted(client, category):
    login(client)
    assert post(client, category=category).status_code == 302
    assert saved_expenses()[0]["category"] == category


@pytest.mark.parametrize("amount, saved", [
    ("0.01", 0.01), ("5", 5), ("19.9", 19.9), ("9999999.99", 9999999.99), ("10000000", 10000000),
])
def test_amounts_within_limits_are_accepted(client, amount, saved):
    login(client)
    assert post(client, amount=amount).status_code == 302
    assert [row["amount"] for row in saved_expenses()] == [saved]


def test_every_field_is_trimmed_before_saving(client):
    login(client)
    response = post(
        client, amount=" 12.50 ", category=" Food ", date=" 2025-01-15 ", description="  Lunch  "
    )
    assert response.status_code == 302
    row = saved_expenses()[0]
    assert (row["amount"], row["category"], row["date"], row["description"]) == (
        12.5, "Food", "2025-01-15", "Lunch"
    )


def test_today_is_accepted(client):
    login(client)
    today = date.today().isoformat()
    assert post(client, date=today).status_code == 302
    assert saved_expenses()[0]["date"] == today


def test_leap_day_is_accepted(client):
    login(client)
    assert post(client, date="2024-02-29").status_code == 302
    assert saved_expenses()[0]["date"] == "2024-02-29"


@pytest.mark.parametrize("description", ["", "   "])
def test_blank_description_is_saved_as_null_and_shown_as_dash(client, description):
    user_id = login(client)
    db.create_expense(user_id, 10, "Food", "2025-01-10", "Snack")
    before = get_page(client, "/profile")
    assert "—" not in [e["text"].strip() for e in before.elements]

    assert post(client, description=description).status_code == 302
    assert saved_expenses()[1]["description"] is None
    after = get_page(client, "/profile")
    assert "—" in [e["text"].strip() for e in after.elements]


def test_missing_description_is_saved_as_null(client):
    login(client)
    data = form_data()
    del data["description"]
    assert client.post("/expenses/add", data=data).status_code == 302
    assert saved_expenses()[0]["description"] is None


@pytest.mark.parametrize("description", ["x" * 200, "₹" * 200, "  " + "x" * 200 + "  "])
def test_description_of_200_characters_is_accepted(client, description):
    login(client)
    assert post(client, description=description).status_code == 302
    assert saved_expenses()[0]["description"] == description.strip()


def test_sql_injection_in_description_is_saved_as_text(client):
    login(client)
    attack = "x'); DROP TABLE expenses; --"
    assert post(client, description=attack).status_code == 302
    assert [row["description"] for row in saved_expenses()] == [attack]


# ---------------------------------------------------------------- #
# Validation errors                                                #
# ---------------------------------------------------------------- #

@pytest.mark.parametrize("amount", [
    "", "   ", "0", "0.00", "-5", "-0.01", "abc", "nan", "NaN", "sNaN",
    "inf", "-inf", "Infinity", "1,000", "₹50", "1 000", "1.2.3",
])
def test_invalid_amount_is_rejected(client, amount):
    login(client)
    assert_rejected(post(client, amount=amount), AMOUNT_ERROR)


@pytest.mark.parametrize("amount", ["10000000.01", "10000001", "9" * 400])
def test_amount_over_maximum_is_rejected(client, amount):
    login(client)
    assert_rejected(post(client, amount=amount), MAX_ERROR)


@pytest.mark.parametrize("amount", ["10.123", "0.001", "9999999.999"])
def test_more_than_two_decimal_places_is_rejected(client, amount):
    login(client)
    assert_rejected(post(client, amount=amount), DECIMALS_ERROR)


@pytest.mark.parametrize("category", ["", "   ", "Travel", "food", "FOOD", "Food,Bills", "' OR 1=1 --"])
def test_unknown_category_is_rejected(client, category):
    login(client)
    assert_rejected(post(client, category=category), CATEGORY_ERROR)


@pytest.mark.parametrize("text", [
    "", "   ", "abc", "2025-02-30", "2025-02-29", "2025-13-01", "15/01/2025", "' OR 1=1 --",
])
def test_invalid_date_is_rejected(client, text):
    login(client)
    assert_rejected(post(client, date=text), DATE_ERROR)


def test_future_date_is_rejected(client):
    login(client)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for text in (tomorrow, "9999-12-31"):
        assert_rejected(post(client, date=text), FUTURE_ERROR)


def test_unpadded_date_is_never_stored_unpadded(client):
    # The spec doesn't say if "2025-1-5" is valid, but stored dates are
    # YYYY-MM-DD, because the profile sorts and filters them as text.
    login(client)
    assert post(client, date="2025-1-5").status_code in (200, 302)
    assert [row["date"] for row in saved_expenses()] in ([], ["2025-01-05"])


@pytest.mark.parametrize("length", [201, 10000])
def test_long_description_is_rejected(client, length):
    login(client)
    assert_rejected(post(client, description="x" * length), DESCRIPTION_ERROR)


@pytest.mark.parametrize("field, error", [
    ("amount", AMOUNT_ERROR), ("category", CATEGORY_ERROR), ("date", DATE_ERROR),
])
def test_missing_field_counts_as_blank(client, field, error):
    login(client)
    data = form_data()
    del data[field]
    assert_rejected(client.post("/expenses/add", data=data), error)


def test_empty_post_shows_only_the_first_error(client):
    login(client)
    assert_rejected(client.post("/expenses/add", data={}), AMOUNT_ERROR)


@pytest.mark.parametrize("changes, error", [
    ({"amount": "-0.001"}, AMOUNT_ERROR),
    ({"amount": "10000000.001"}, MAX_ERROR),
    ({"amount": "abc", "category": ""}, AMOUNT_ERROR),
    ({"amount": "1.234", "category": ""}, DECIMALS_ERROR),
    ({"category": "", "date": "abc"}, CATEGORY_ERROR),
    ({"date": "abc", "description": "x" * 201}, DATE_ERROR),
    ({"date": "9999-12-31", "description": "x" * 201}, FUTURE_ERROR),
])
def test_first_error_in_table_order_is_shown(client, changes, error):
    login(client)
    assert_rejected(post(client, **changes), error)


@pytest.mark.parametrize("changes, error", [
    ({"amount": "-5"}, AMOUNT_ERROR),
    ({"amount": "10000001"}, MAX_ERROR),
    ({"amount": "1.234"}, DECIMALS_ERROR),
    ({"category": ""}, CATEGORY_ERROR),
    ({"date": ""}, DATE_ERROR),
    ({"date": "9999-12-31"}, FUTURE_ERROR),
    ({"description": "x" * 201}, DESCRIPTION_ERROR),
])
def test_rejected_form_keeps_entered_values(client, changes, error):
    login(client)
    data = form_data(**{"category": "Health", **changes})
    page = assert_rejected(client.post("/expenses/add", data=data), error)
    assert page.value("amount") == data["amount"]
    assert page.selected_category() == data["category"]
    assert page.value("date") == data["date"]
    assert page.value("description") == data["description"]


def test_error_uses_auth_error_class(client):
    login(client)
    page = assert_rejected(post(client, amount=""), AMOUNT_ERROR)
    assert "auth-error" in page.find(role="alert")[0]["attrs"].get("class", "").split()


def test_failed_save_does_not_flash_success(client):
    login(client)
    post(client, amount="0")
    assert "Expense added." not in client.get("/profile").get_data(as_text=True)


# ---------------------------------------------------------------- #
# Escaping                                                         #
# ---------------------------------------------------------------- #

HTML_TEXT = '"><script>alert(1)</script>'


def test_html_in_description_is_escaped_on_form(client):
    login(client)
    response = post(client, amount="0", description=HTML_TEXT)
    assert "<script>alert(1)</script>" not in response.get_data(as_text=True)
    assert Page(response.get_data(as_text=True)).value("description") == HTML_TEXT


def test_html_in_amount_and_date_is_escaped_on_form(client):
    login(client)
    response = post(client, amount=HTML_TEXT, date=HTML_TEXT)
    assert "<script>alert(1)</script>" not in response.get_data(as_text=True)


def test_html_in_description_is_escaped_on_profile(client):
    login(client)
    assert post(client, description=HTML_TEXT).status_code == 302
    html = client.get("/profile").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert HTML_TEXT in [e["text"].strip() for e in Page(html).elements]


def test_password_hash_is_never_shown(client):
    login(client)
    assert "secret-hash-value" not in client.get("/expenses/add").get_data(as_text=True)
    assert "secret-hash-value" not in post(client, amount="0").get_data(as_text=True)


# ---------------------------------------------------------------- #
# Profile link and database helper                                 #
# ---------------------------------------------------------------- #

@pytest.mark.parametrize("has_expense", [False, True])
def test_profile_links_to_add_expense(client, has_expense):
    user_id = login(client)
    if has_expense:
        db.create_expense(user_id, 10, "Food", "2025-01-15")
    links = get_page(client, "/profile").find("a", href="/expenses/add")
    assert any("Add expense" in link["text"] for link in links)


def test_create_expense_inserts_one_row_and_returns_its_id(app):
    user_id = add_user()
    first_id = db.create_expense(user_id, 99.5, "Bills", "2025-01-15", "Power")
    second_id = db.create_expense(user_id, 10, "Food", "2025-01-16")

    first, second = saved_expenses()
    assert (first["id"], second["id"]) == (first_id, second_id)
    assert (first["user_id"], first["amount"], first["category"], first["date"], first["description"]) == (
        user_id, 99.5, "Bills", "2025-01-15", "Power"
    )
    assert second["description"] is None
