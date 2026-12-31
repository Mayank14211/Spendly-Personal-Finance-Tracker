import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).parent.parent.parent / "spendly.db"

# The largest integer SQLite can store. Larger values raise OverflowError.
MAX_ID = 2**63 - 1


def get_db():
    """Open a connection to the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create database tables if they don't exist."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            date TEXT NOT NULL,
            description TEXT,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()


def get_user_by_email(email):
    """Fetch a user by email address. Returns None if not found."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = cursor.fetchone()
    conn.close()
    return user


def get_user_by_id(user_id):
    """Fetch a user by ID. Returns None if not found."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    conn.close()
    return user


def create_user(name, email, password_hash):
    """Create a new user. Returns the new user's ID."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        (name, email, password_hash),
    )
    conn.commit()
    user_id = cursor.lastrowid
    conn.close()
    return user_id


def create_expense(user_id, amount, category, date, description=None):
    """Create a new expense. Returns the new expense's ID."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, date, description),
    )
    conn.commit()
    expense_id = cursor.lastrowid
    conn.close()
    return expense_id


def get_expense(expense_id, user_id):
    """Fetch one of a user's expenses.

    Returns None if it doesn't exist or belongs to another user.
    """
    if expense_id > MAX_ID:
        return None

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, user_id),
    )
    expense = cursor.fetchone()
    conn.close()
    return expense


def update_expense(expense_id, user_id, amount, category, date, description=None):
    """Update one of a user's expenses. Returns False if no expense matched."""
    if expense_id > MAX_ID:
        return False

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE expenses
        SET amount = ?, category = ?, date = ?, description = ?
        WHERE id = ? AND user_id = ?
        """,
        (amount, category, date, description, expense_id, user_id),
    )
    conn.commit()
    was_updated = cursor.rowcount == 1
    conn.close()
    return was_updated


def delete_expense(expense_id, user_id):
    """Delete one of a user's expenses. Returns False if no expense matched."""
    if expense_id > MAX_ID:
        return False

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM expenses WHERE id = ? AND user_id = ?",
        (expense_id, user_id),
    )
    conn.commit()
    was_deleted = cursor.rowcount == 1
    conn.close()
    return was_deleted


def get_expense_summary(user_id, month, start_date=None, end_date=None):
    """Fetch total, total for one month ("YYYY-MM") and expense count.

    Dates are inclusive "YYYY-MM-DD" text. None means no limit on that side.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT COALESCE(SUM(amount), 0) AS total_spent,
               COALESCE(SUM(CASE WHEN substr(date, 1, 7) = :month THEN amount END), 0) AS month_spent,
               COUNT(*) AS transaction_count
        FROM expenses
        WHERE user_id = :user_id
          AND (:start_date IS NULL OR date >= :start_date)
          AND (:end_date IS NULL OR date <= :end_date)
        """,
        {
            "user_id": user_id,
            "month": month,
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    summary = cursor.fetchone()
    conn.close()
    return summary


def get_recent_expenses(user_id, limit=5, start_date=None, end_date=None):
    """Fetch a user's most recent expenses, newest first.

    limit=None fetches every match. Dates work as in get_expense_summary().
    """
    if limit is None:
        limit = -1  # SQLite treats a negative limit as unlimited

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, date, description, category, amount
        FROM expenses
        WHERE user_id = :user_id
          AND (:start_date IS NULL OR date >= :start_date)
          AND (:end_date IS NULL OR date <= :end_date)
        ORDER BY date DESC, id DESC
        LIMIT :limit
        """,
        {
            "user_id": user_id,
            "start_date": start_date,
            "end_date": end_date,
            "limit": limit,
        },
    )
    expenses = cursor.fetchall()
    conn.close()
    return expenses


def get_category_totals(user_id, start_date=None, end_date=None):
    """Fetch a user's total spending per category, highest first.

    Dates work as in get_expense_summary().
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT category, SUM(amount) AS total
        FROM expenses
        WHERE user_id = :user_id
          AND (:start_date IS NULL OR date >= :start_date)
          AND (:end_date IS NULL OR date <= :end_date)
        GROUP BY category
        ORDER BY total DESC, category
        """,
        {"user_id": user_id, "start_date": start_date, "end_date": end_date},
    )
    totals = cursor.fetchall()
    conn.close()
    return totals


def seed_db():
    """Insert sample data if not already present."""
    conn = get_db()
    cursor = conn.cursor()

    # Check if data already exists
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    # Insert demo user
    password_hash = generate_password_hash("demo123")
    cursor.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", "demo@spendly.com", password_hash),
    )

    # Get the demo user's ID
    cursor.execute("SELECT id FROM users WHERE email = ?", ("demo@spendly.com",))
    user_id = cursor.fetchone()[0]

    # Insert 8 sample expenses across all categories
    expenses = [
        (50.00, "Food", "2026-04-01", "Lunch at cafe"),
        (25.50, "Transport", "2026-04-03", "Uber ride"),
        (120.00, "Bills", "2026-04-05", "Electricity bill"),
        (45.00, "Health", "2026-04-07", "Pharmacy"),
        (80.00, "Entertainment", "2026-04-10", "Movie tickets"),
        (200.00, "Shopping", "2026-04-12", "New clothes"),
        (35.00, "Other", "2026-04-15", "Random purchase"),
        (60.00, "Food", "2026-04-18", "Dinner with friends"),
    ]

    cursor.executemany(
        "INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)",
        [(user_id, *exp) for exp in expenses],
    )

    conn.commit()
    conn.close()
