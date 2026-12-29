# Step 07: Add Expense

## Overview
The profile page shows real expenses, but users have no way to enter them: `/expenses/add` is still a placeholder, so data only comes from the seed scripts. This step replaces the placeholder with a working form. A logged-in user enters an amount, category, date and optional description, and the new expense is included in their profile totals, transactions and breakdown.

## Depends on
- Step 1: Database setup (`expenses` table)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 5: Backend Routes for Profile (shows the saved expenses)
- Step 6: Date Filter for Profile Page (`parse_date()`)

## New dependencies
None

## Routes
Replace the placeholder `add_expense()` route, which currently accepts only `GET`.

For both methods, run the same checks as `/profile` first:
- Not logged in: redirect to `/login`
- Session points to a user that no longer exists: remove `user_id` from the session, then redirect to `/login`

### `GET /expenses/add` (modified)
Show the form with today's date filled in, no category selected, and the other fields empty.

### `POST /expenses/add` (new)
- **Valid:** save the expense, flash "Expense added.", and redirect to `/profile`. Redirecting stops a page refresh from saving the expense twice.
- **Invalid:** save nothing. Show the form again with status 200, one error message, and the values the user entered.

Trim every field, then check them in this order and show the first error:

| Field | Rule | Error |
| --- | --- | --- |
| `amount` | A number greater than 0 | "Please enter an amount greater than 0." |
| `amount` | At most 10,000,000 | "Amount must be ₹10,000,000 or less." |
| `amount` | At most 2 decimal places | "Amount can have at most 2 decimal places." |
| `category` | Exactly one of the names in `CATEGORIES` | "Please choose a category." |
| `date` | A real date, not blank | "Please enter a valid date." |
| `date` | Not after today | "Date cannot be in the future." |
| `description` | Optional, at most 200 characters | "Description must be 200 characters or less." |

Missing fields count as blank. `abc`, `nan`, `inf` and `1,000` are not valid amounts.

Editing and deleting expenses stay as placeholders (Steps 8–9). Custom categories, receipts, recurring expenses and CSRF tokens are also out of scope.

## Database changes
No schema changes. Add one helper to `database/db.py`, following the pattern of `create_user()`:

- `create_expense(user_id, amount, category, date, description=None)`: inserts one row and returns the new expense's ID

Store a blank description as `NULL`. The profile page already shows it as "—".

## Templates
**Create `templates/add_expense.html`**, extending `base.html`:

- Reuse the layout and classes of `login.html`: `auth-section`, `auth-card`, `form-group`, `form-input`, `btn-submit`
- A `POST` form with a `<label>` for each field:
  - Amount (₹): `type="number"`, `min="0.01"`, `max="10000000"`, `step="0.01"`, required
  - Category: `<select>` built from `categories`, starting with an empty "Choose a category" option, required
  - Date: `type="date"`, with `max` set to today, required
  - Description: `type="text"`, `maxlength="200"`, marked as optional
- An "Add expense" button and a "Cancel" link to `/profile`
- The error message in `auth-error` with `role="alert"`

**Modify `templates/profile.html`:**

- Add an "Add expense" link to `/expenses/add` in the Transactions section header, visible even when there are no expenses
- Show flashed messages at the top of the page with `role="status"`. This confirms the save even when an older expense does not appear in the 5 most recent.

"Upgrade", "Help & Settings" and "View All" stay unchanged.

## Files to create or change
- `expense-tracker/app.py`: add `CATEGORIES`, a validation helper, and the working route, moved out of the placeholder section
- `expense-tracker/database/db.py`: add `create_expense()`
- `expense-tracker/templates/add_expense.html`: new form page
- `expense-tracker/templates/profile.html`: add the link, the success message and their styles
- `expense-tracker/static/css/style.css`: only if the form needs a style that does not exist yet
- `expense-tracker/tests/test_add_expense.py`: new tests

## Rules for implementation
- No ORMs. Use `sqlite3` through `get_db()`, and close every connection.
- Use parameterized queries only.
- Take the user ID from the session only. Ignore any `user_id` sent with the form.
- Validate everything on the server. The browser's `required`, `min`, `max` and `maxlength` checks can be bypassed.
- Define the categories once, as `CATEGORIES` in `app.py`: Food, Transport, Bills, Health, Entertainment, Shopping, Other. Use it for both the dropdown and validation.
- Parse the amount with `Decimal`, not `float`, so the decimal places can be checked exactly. Reject non-finite values before comparing, and check the maximum before the decimal places. Convert to `float` only when saving, because the column is `REAL`.
- Reuse `parse_date()`. It returns `None` for a blank date, which must be an error here.
- Put validation in a small helper function, separate from the route. Pass today's date to it, so it can be tested with a fixed date.
- Rely on Jinja2 autoescaping, including for values put back in the form. Do not use `|safe`.
- Build links and the form action with `url_for()`.
- Use the existing CSS variables, never hardcoded colors.
- The form must work without JavaScript.
- Tests must use the temporary database from `tests/conftest.py`, never the real `spendly.db`.

## Definition of done
- [ ] Logged-out users are redirected to `/login` for both `GET` and `POST`, and nothing is saved
- [ ] A session for a deleted user is cleared and redirected to `/login`, with no server error
- [ ] `/expenses/add` shows the form with all 7 categories and today's date
- [ ] A valid expense is saved once, for the logged-in user, and redirects to `/profile` with "Expense added."
- [ ] The new expense is included in the profile totals, transactions and breakdown
- [ ] Refreshing the page after saving does not add the expense again
- [ ] Each rule in the validation table shows its error, saves nothing, and keeps the entered values
- [ ] Today's date is accepted and tomorrow's is rejected
- [ ] A blank description is saved as `NULL` and shown as "—"
- [ ] A `user_id` sent with the form is ignored
- [ ] HTML in the description is shown as text on both the form and the profile page
- [ ] The profile page links to the form, including when the user has no expenses
- [ ] The form is usable on a mobile-width screen
- [ ] `pytest` passes, with existing tests unchanged and the real `spendly.db` untouched
