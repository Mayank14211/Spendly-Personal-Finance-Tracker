# Step 05: Backend Routes for Profile

## Overview
Step 4 built the profile page design, but only the name and email are real. The totals, transactions, category breakdown and member-since date are hardcoded, so every user sees the same numbers. This step replaces them with data read from the `users` and `expenses` tables for the logged-in user, and handles users who have no expenses yet.

## Depends on
- Step 1: Database setup (`users` and `expenses` tables)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 4: Profile Page Design (`profile.html`)

## New dependencies
None

## Routes
No new routes. Modify the existing one:

### `GET /profile` (modified)
- Not logged in: redirect to `/login` (existing behavior)
- Session points to a user that no longer exists: remove `user_id` from the session, then redirect to `/login`. Today `/profile` and `/login` redirect to each other forever in this case.
- Logged in: fetch the data below and pass it to `profile.html`

| Template variable | Contents |
| --- | --- |
| `user` | `name`, `email` and `member_since` only (e.g. "April 2026", from `created_at`) |
| `summary` | `total_spent`, `month_spent`, `transaction_count`, `top_category`, `top_category_total` |
| `transactions` | The 5 most recent expenses: date, description, category, amount |
| `categories` | One entry per category with expenses: name, total, percent |

Adding, editing and deleting expenses stay as placeholders (Steps 7–9). Date filtering is also out of scope.

## Database changes
No schema changes. Add these read-only helpers to `database/db.py`:

- `get_expense_summary(user_id)`: all-time total and transaction count, plus the total for the current calendar month. Totals are `0`, not `None`, when there are no expenses.
- `get_recent_expenses(user_id, limit=5)`: newest first, ordered by `date DESC, id DESC`
- `get_category_totals(user_id)`: total per category, ordered by total descending, then category name

The top category is the first row of `get_category_totals()`, so it needs no separate query.

## Templates
Modify `templates/profile.html`, keeping the Step 4 layout:

- **User card:** show the real member-since date. Remove the "Super 1 Month" pill, because there is no plan data.
- **Total Spent:** all-time total. Replace "+5% this month" with the current month's total, e.g. "₹1,200 this month".
- **Transactions:** all-time count. Change "Last 30 days" to "All time".
- **Top Category:** real category and its total, or "—" if there are no expenses.
- **Recent Transactions:** loop over `transactions`. Show "—" when the description is empty.
- **Spending Breakdown:** loop over `categories`. Each percentage is that category's share of total spending.
- **Empty state:** with no expenses, show "No expenses yet" in both the transactions and breakdown sections.
- **Category styles:** support all seven fixed categories (Food, Transport, Bills, Health, Entertainment, Shopping, Other). Rename the "Travel" styles to "Transport", and fall back to the "Other" style for unknown values.

"Upgrade", "Help & Settings" and "View All" have no backend yet and stay unchanged.

## Files to create or change
- `expense-tracker/app.py`: update the `/profile` route
- `expense-tracker/database/db.py`: add the three query helpers
- `expense-tracker/templates/profile.html`: replace hardcoded values
- `expense-tracker/seed_expense.py`: fix `DB_PATH`. It points to the empty `expense-tracker/spendly.db`, while the app uses `spendly.db` in the repository root.
- `expense-tracker/tests/test_profile.py`: new tests

## Rules for implementation
- No ORMs. Use `sqlite3` through `get_db()`, and close every connection.
- Use parameterized queries only. Never build SQL with string formatting.
- Every expense query must filter by `user_id`, taken from the session and never from the URL or form data.
- Do not pass `password_hash` to the template.
- Keep SQL in `database/db.py` and formatting out of the queries.
- Format amounts with the ₹ symbol and thousands separators, showing two decimals only when needed (₹1,200 and ₹25.50).
- Format dates like "May 28, 2026". They are stored as `YYYY-MM-DD`.
- Guard against division by zero when calculating percentages.
- Rely on Jinja2 autoescaping for descriptions. Do not use `|safe`.
- Use the existing CSS variables for any new styles.
- Tests must use a temporary database. Set `database.db.DB_PATH` before importing `app`, because importing it runs `init_db()` and `seed_db()`.

## Definition of done
- [ ] `/profile` shows the logged-in user's own totals, transactions and categories, matching the database
- [ ] No hardcoded financial values, plan name or member-since date remain in `profile.html`
- [ ] Two users with different expenses each see only their own data
- [ ] A user with no expenses sees ₹0 and "No expenses yet", with no errors
- [ ] Recent transactions show at most 5 rows, newest first
- [ ] Category percentages are shares of total spending and add up to about 100% (allowing for rounding)
- [ ] Logged-out users are redirected to `/login`
- [ ] A session for a deleted user is cleared and reaches `/login` without a redirect loop
- [ ] `python seed_expense.py <user_id>` adds expenses that appear on that user's profile
- [ ] `pytest` passes without changing the real `spendly.db`
