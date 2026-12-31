# Step 08: Edit Expense

## Overview
Users can add expenses but cannot correct them: `/expenses/<id>/edit` is still a placeholder, so a typo in an amount stays in the totals. This step replaces the placeholder with a working form. A logged-in user opens one of their own expenses from the profile page, changes any field, and the profile totals, transactions and breakdown update to match.

## Depends on
- Step 1: Database setup (`expenses` table)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 5: Backend Routes for Profile (transaction list)
- Step 6: Date Filter for Profile Page (lists older expenses, so they can be reached)
- Step 7: Add Expense (`CATEGORIES`, `validate_expense()`, form layout, success message)

## New dependencies
None

## Routes
Replace the placeholder `edit_expense(id)` route, which currently accepts only `GET`. Keep its name and URL.

For both methods, run these checks in order, before validating the form:
1. Not logged in: redirect to `/login`
2. Session points to a user that no longer exists: remove `user_id` from the session, then redirect to `/login` (`get_logged_in_user()` does this)
3. The expense does not exist, or belongs to another user: return 404. Use the same response for both, so a user cannot find out which IDs exist.

An ID too large for SQLite (above 9223372036854775807) must also return 404. Without a check, `sqlite3` raises `OverflowError` and the user sees a 500.

### `GET /expenses/<int:id>/edit` (modified)
Show the form filled in with the saved values:
- Amount with 2 decimal places and no commas or symbol, such as `1250.50`
- A `NULL` description as an empty field, not "None" or "—"
- If the saved category is not in `CATEGORIES`, select "Choose a category", so the user must pick a valid one

### `POST /expenses/<int:id>/edit` (new)
- **Valid:** update the expense, flash "Expense updated.", and redirect to `/profile`. Saving without changing anything also counts as valid.
- **Invalid:** change nothing. Show the form again with status 200, one error message, and the values the user entered, not the saved ones.

Use the same trimming, rules, order and error messages as Step 7, by calling `validate_expense()`. Do not copy the rules.

Deleting expenses stays as a placeholder (Step 9). A working "View All" page, returning to the filtered profile view after saving, edit history and CSRF tokens are also out of scope.

## Database changes
No schema changes. In `database/db.py`:

- Add `get_expense(expense_id, user_id)`: returns the row, or `None` if it does not exist or belongs to another user
- Add `update_expense(expense_id, user_id, amount, category, date, description=None)`: updates one row and returns `True`, or `False` if no row matched
- Change `get_recent_expenses()` to also select `id`, so the profile page can link to each expense

Both new helpers must include `user_id` in the `WHERE` clause. Never update `id`, `user_id` or `created_at`. Store a blank description as `NULL`.

## Templates
**Create `templates/_expense_fields.html`:** move the four form fields (amount, category, date, description) here from `add_expense.html`, unchanged. Both forms include it, so the fields are defined once.

**Modify `templates/add_expense.html`:** include the shared fields. The page must look and work exactly as before.

**Create `templates/edit_expense.html`**, extending `base.html`:

- Same layout and classes as `add_expense.html`, with the title and heading "Edit expense"
- A `POST` form whose action is this expense's edit URL
- A "Save changes" button and a "Cancel" link to `/profile`
- The error message in `auth-error` with `role="alert"`

**Modify `templates/profile.html`:**

- Add a last column to the transactions table with an "Edit" link on every row
- Give the column a header, and each link an `aria-label` that names the expense, such as "Edit Lunch at cafe, May 28, 2026"
- Keep the description cell as it is. Existing tests check for `<td>—</td>`.

The existing success message already shows "Expense updated.", so it needs no change.

## Files to create or change
- `expense-tracker/app.py`: add the working route, moved out of the placeholder section, and include `id` in `build_transactions()`
- `expense-tracker/database/db.py`: add `get_expense()` and `update_expense()`, and select `id` in `get_recent_expenses()`
- `expense-tracker/templates/_expense_fields.html`: new shared form fields
- `expense-tracker/templates/add_expense.html`: use the shared fields
- `expense-tracker/templates/edit_expense.html`: new form page
- `expense-tracker/templates/profile.html`: add the "Edit" column and its styles
- `expense-tracker/tests/test_edit_expense.py`: new tests

## Rules for implementation
- No ORMs. Use `sqlite3` through `get_db()`, and close every connection.
- Use parameterized queries only.
- Take the user ID from the session and the expense ID from the URL. Ignore any `id` or `user_id` sent with the form.
- Check ownership on `POST` as well as `GET`. If `update_expense()` returns `False`, return 404, because the expense may have been deleted after the form was opened.
- `GET` must never change data.
- Reuse `CATEGORIES`, `validate_expense()` and `get_logged_in_user()`.
- Return 404 with Flask's `abort(404)`. A custom error page is not needed.
- Rely on Jinja2 autoescaping, including inside `aria-label`. Do not use `|safe`.
- Build links and the form action with `url_for()`.
- Use the existing CSS variables, never hardcoded colors.
- The form must work without JavaScript.
- Tests must use the temporary database from `tests/conftest.py`, never the real `spendly.db`.

## Definition of done
- [ ] Logged-out users are redirected to `/login` for both `GET` and `POST`, and nothing changes
- [ ] A session for a deleted user is cleared and redirected to `/login`, with no server error
- [ ] Another user's expense, a missing ID and a very large ID all return 404 for both methods, and nothing changes
- [ ] The form shows the saved values, including an empty field for a `NULL` description
- [ ] An expense with an unknown category opens without an error and needs a valid category before saving
- [ ] A valid edit updates only that expense and redirects to `/profile` with "Expense updated."
- [ ] `id`, `user_id` and `created_at` stay the same after an edit, even if the form sends different values
- [ ] The number of expenses stays the same after an edit
- [ ] The profile totals, transactions and breakdown show the new values
- [ ] Each Step 7 validation error appears, changes nothing, and keeps the entered values
- [ ] Clearing the description saves `NULL`, shown as "—" on the profile page
- [ ] HTML in the description is shown as text on the form and the profile page, including in the link's `aria-label`
- [ ] Every row in the transactions table links to its own edit page, with and without a date filter
- [ ] The add expense page works as before
- [ ] The form and the transactions table are usable on a mobile-width screen
- [ ] `pytest` passes, with existing tests unchanged and the real `spendly.db` untouched
