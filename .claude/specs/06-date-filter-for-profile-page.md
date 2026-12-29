# Step 06: Date Filter for Profile Page

## Overview
The profile page always shows all-time figures, so users cannot see what they spent in a particular period. This step adds a date filter to `/profile`. The chosen range applies to the summary cards, the transactions and the category breakdown together. The range lives in the URL, so a filtered page can be refreshed or bookmarked. Without a filter, the page works exactly as it does after Step 5.

## Depends on
- Step 1: Database setup (`expenses.date`, stored as `YYYY-MM-DD` text)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 5: Backend Routes for Profile (query helpers, `build_*` functions and dynamic template)

## New dependencies
None

## Routes
No new routes. Modify the existing one:

### `GET /profile` (modified)
Accepts two optional query parameters, for example `/profile?start_date=2026-04-01&end_date=2026-04-15`:

| Parameter | Meaning |
| --- | --- |
| `start_date` | First day to include (`YYYY-MM-DD`) |
| `end_date` | Last day to include (`YYYY-MM-DD`) |

| Input | Result |
| --- | --- |
| Both missing or blank | All-time view, as in Step 5 |
| Only one given | Open-ended range: from that date onwards, or up to that date |
| Both given | Expenses on or between the two dates |
| Either is not a real date (`abc`, `2026-02-30`) | All-time view with the error "Please enter valid dates." |
| `start_date` is after `end_date` | All-time view with the error "Start date must be on or before end date." |

Invalid input returns the page with status 200, never a server error. The login and deleted-user checks from Step 5 still run first.

Pass one new variable, `date_filter`, to `profile.html`:

| Key | Contents |
| --- | --- |
| `start_date`, `end_date` | Applied dates as `YYYY-MM-DD`, or `""` |
| `is_active` | `True` when a valid filter is applied |
| `label` | "All time", "Apr 1, 2026 – Apr 15, 2026", "From Apr 1, 2026" or "Up to Apr 15, 2026" |
| `presets` | List of quick filters, each with `name`, `url` and `is_selected` |
| `error` | Error message, or `None` |

Quick filters, calculated from today's date:

| Name | Range |
| --- | --- |
| All time | No dates |
| This month | First to last day of the current month |
| Last 30 days | Today and the 29 days before it |
| Last 90 days | Today and the 89 days before it |

A preset is selected when its dates match the applied dates. On an error, no preset is selected.

## Database changes
No schema changes. Add optional `start_date=None` and `end_date=None` parameters to the three existing helpers in `database/db.py`. Add them last, so existing calls keep working:

- `get_expense_summary(user_id, month, start_date=None, end_date=None)`
- `get_recent_expenses(user_id, limit=5, start_date=None, end_date=None)`
- `get_category_totals(user_id, start_date=None, end_date=None)`

Both dates are inclusive, and `None` means no limit on that side. Because dates are stored as `YYYY-MM-DD`, comparing them as text gives the correct order. The SQL can stay fixed:

```sql
WHERE user_id = ?
  AND (? IS NULL OR date >= ?)
  AND (? IS NULL OR date <= ?)
```

`get_recent_expenses()` also accepts `limit=None` for no limit (SQLite treats `LIMIT -1` as unlimited).

## Templates
Modify `templates/profile.html`:

- **Filter bar:** add it between the user card and the summary cards. It contains the preset links and a `GET` form with two labelled `<input type="date">` fields, an "Apply" button, and a "Clear" link to `/profile` when a filter is active. Fill the inputs with the applied dates.
- **Error:** show `date_filter.error` in the filter bar with `role="alert"`.
- **Total Spent:** total for the range. Show "₹X this month" underneath only when no filter is active; otherwise show the range label.
- **Transactions:** count for the range, with the range label replacing "All time".
- **Top Category:** top category within the range.
- **Transactions table:** without a filter, keep "Recent Transactions" and the 5-row limit. With a filter, change the heading to "Transactions" and list every match, so the rows agree with the count and total.
- **Spending Breakdown:** percentages are shares of spending within the range.
- **Empty state:** show "No expenses in this period" when a filter is active, and keep "No expenses yet" otherwise.

The filter must work without JavaScript. "Upgrade", "Help & Settings" and "View All" stay unchanged.

## Files to create or change
- `expense-tracker/app.py`: read and validate the dates, build `date_filter`, and pass the range to the `build_*` functions
- `expense-tracker/database/db.py`: add the optional date parameters
- `expense-tracker/templates/profile.html`: add the filter bar, its styles, and the range-aware text
- `expense-tracker/tests/test_date_filter.py`: new tests

## Rules for implementation
- No ORMs. Use `sqlite3` through `get_db()`, and close every connection.
- Use parameterized queries only. Never put dates into SQL with string formatting.
- Every expense query must still filter by `user_id` from the session. Never accept a user ID from the URL.
- Validate dates on the server with `datetime.strptime(value, "%Y-%m-%d")`; the browser's date picker can be bypassed. Convert valid dates back with `.date().isoformat()`, so `2026-4-1` becomes `2026-04-01` before it is compared as text.
- Put date parsing and preset building in small helper functions, separate from the route.
- Get today's date once per request and pass it to the helpers, so they can be tested with a fixed date.
- Build preset links with `url_for()`.
- Rely on Jinja2 autoescaping. Do not use `|safe`, and do not repeat invalid input back on the page.
- Reuse the `inr` filter for amounts.
- Use the existing CSS variables, keep the styles with the other profile styles in `profile.html`, and make the filter bar wrap on small screens.
- Tests must use the temporary database from `tests/conftest.py`, never the real `spendly.db`.

## Definition of done
- [ ] `/profile` without parameters shows the same data as Step 5, and the existing tests pass unchanged
- [ ] A valid range updates the summary cards, transactions and breakdown together
- [ ] Expenses dated exactly on the start or end date are included
- [ ] A range with only a start date or only an end date works
- [ ] Each quick filter applies the correct dates and is highlighted when selected
- [ ] A filtered view lists every matching transaction, including when there are more than 5
- [ ] The date inputs keep the applied dates, and "Clear" returns to the all-time view
- [ ] Invalid dates and reversed ranges show an error with all-time data, and never a server error
- [ ] A range with no expenses shows ₹0 and "No expenses in this period"
- [ ] A filtered page shows only the logged-in user's expenses
- [ ] Logged-out users are redirected to `/login`, with or without date parameters
- [ ] The filter bar is usable on a mobile-width screen
- [ ] `pytest` passes without changing the real `spendly.db`
