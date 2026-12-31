# Step 09: Delete Expense

## Overview
Users can add and edit expenses but cannot remove them: `/expenses/<id>/delete` is still a placeholder, so a duplicate or mistaken expense stays in the totals. This step replaces the placeholder with a confirmation page. A logged-in user clicks "Delete" next to one of their own expenses on the profile page, checks the details, and confirms. The expense is then permanently removed, and the profile totals, transactions and breakdown update to match.

## Depends on
- Step 1: Database setup (`expenses` table)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 5: Backend Routes for Profile (transaction list)
- Step 7: Add Expense (success message)
- Step 8: Edit Expense (`get_expense()`, "Actions" column)

## New dependencies
None

## Routes
Replace the placeholder `delete_expense(id)` route, which currently accepts only `GET`. Keep its name and URL.

For both methods, run these checks in order, as in Step 8:
1. Not logged in: redirect to `/login`
2. Session points to a user that no longer exists: remove `user_id` from the session, then redirect to `/login` (`get_logged_in_user()` does this)
3. The expense does not exist, belongs to another user, or has an ID too large for SQLite: return 404. `get_expense()` returns `None` in all three cases, so the responses are the same.

### `GET /expenses/<int:id>/delete` (modified)
Show a confirmation page with the expense's amount, category, date and description. Delete nothing. Links can be opened by accident, by a browser preloading pages, or by another site, so a `GET` must never remove data.

### `POST /expenses/<int:id>/delete` (new)
Delete the expense, flash "Expense deleted.", and redirect to `/profile`. The form has no fields to validate.

If the expense was already deleted, for example by submitting twice or from another tab, return 404.

Undo, deleting several expenses at once, returning to the filtered profile view, a JavaScript confirmation dialog and CSRF tokens are out of scope.

## Database changes
No schema changes. In `database/db.py`:

- Add `delete_expense(expense_id, user_id)`: deletes one row and returns `True`, or `False` if no row matched. Include `user_id` in the `WHERE` clause.

The row is removed for good, not marked as deleted.

The helper and the route would both be called `delete_expense`. If `app.py` imports the helper by that name, the route replaces it, and the route then calls itself instead of the database. Import it as `from database.db import delete_expense as delete_expense_row`, or use the same alias inside the existing import list.

## Templates
**Create `templates/delete_expense.html`**, extending `base.html`:

- Same layout and classes as `edit_expense.html`, with the title and heading "Delete expense"
- A subtitle that says "This cannot be undone"
- The expense's details, using the `inr` and `nice_date` filters. Show an empty description as "—".
- A `POST` form whose action is this expense's delete URL, with a "Delete expense" button in the danger color
- A "Cancel" link to `/profile`

**Modify `templates/profile.html`:**

- Add a "Delete" link after the "Edit" link in the "Actions" column of every row, pointing to the confirmation page
- Give each link an `aria-label` that names the expense, such as "Delete Lunch at cafe, May 28, 2026"
- Use the danger color, and leave enough space between the two links to avoid tapping the wrong one

The existing success message already shows flashed text, so it needs no change.

## Files to create or change
- `expense-tracker/app.py`: add the working route in its own section after "Edit expense", and remove the placeholder section, which is then empty
- `expense-tracker/database/db.py`: add `delete_expense()`
- `expense-tracker/templates/delete_expense.html`: new confirmation page
- `expense-tracker/templates/profile.html`: add the "Delete" links and their styles
- `expense-tracker/static/css/style.css`: add the danger button and expense detail styles
- `expense-tracker/tests/test_delete_expense.py`: new tests

## Rules for implementation
- No ORMs. Use `sqlite3` through `get_db()`, and close every connection.
- Use parameterized queries only.
- Take the user ID from the session and the expense ID from the URL. Ignore any `id` or `user_id` sent with the form.
- Check ownership on `POST` as well as `GET`. If the helper returns `False`, return 404 and do not flash a success message.
- Only `POST` may delete. The profile page must link to the confirmation page, not submit a delete directly.
- Reuse `get_logged_in_user()` and `get_expense()`.
- Return 404 with Flask's `abort(404)`. A custom error page is not needed.
- Rely on Jinja2 autoescaping, including inside `aria-label`. Do not use `|safe`.
- Build links and the form action with `url_for()`.
- Use the existing CSS variables, such as `--danger`, never hardcoded colors.
- Deleting must work without JavaScript.
- Tests must use the temporary database from `tests/conftest.py`, never the real `spendly.db`.

## Definition of done
- [ ] Logged-out users are redirected to `/login` for both `GET` and `POST`, and nothing is deleted
- [ ] A session for a deleted user is cleared and redirected to `/login`, with no server error
- [ ] Another user's expense, a missing ID and a very large ID all return 404 for both methods, and nothing is deleted
- [ ] The confirmation page shows the amount, category, date and description, with "—" for an empty description
- [ ] Opening the confirmation page, or clicking "Cancel", deletes nothing
- [ ] Confirming deletes only that expense and redirects to `/profile` with "Expense deleted."
- [ ] An `id` or `user_id` sent with the form has no effect
- [ ] Submitting the same delete twice returns 404 the second time, with no server error
- [ ] The profile totals, transactions and breakdown no longer include the expense
- [ ] Deleting the only expense leaves a working profile page that shows "No expenses yet"
- [ ] HTML in the description is shown as text on the confirmation page and in the link's `aria-label`
- [ ] Every row in the transactions table links to its own confirmation page, with and without a date filter
- [ ] The "Edit" links, add page and edit page work as before
- [ ] The confirmation page and the transactions table are usable on a mobile-width screen
- [ ] `pytest` passes, with existing tests unchanged and the real `spendly.db` untouched
