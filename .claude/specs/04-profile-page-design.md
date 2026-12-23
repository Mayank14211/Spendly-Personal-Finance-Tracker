# Step 04: Profile Page Design

## Overview
Implement the user profile page where logged-in users can view their account information. This page serves as a personal dashboard for the user's identity within the application and ensures that account-specific data is only accessible to the authenticated owner.

## New dependencies
None

## Depends on
- Step 1: Database setup (schema must exist)
- Step 2: Registration (user accounts must be creatable)
- Step 3: Login + Logout (session must be set; `/profile` must be a protected route)

## Routes
- `GET /profile`: Update the existing placeholder route to fetch the current user's data from the database and render the `profile.html` template. 
- Access Control: The route must check if `session["user_id"]` exists. If not, redirect the user to the login page.

## Database changes
None (The existing `users` and `expenses` tables are sufficient.).

## Templates
- Create `templates/profile.html`: A new page that extends `base.html`. It should display the user's name and email address in a clean, centered profile card.
  1. **User info card** — avatar initials, name, email, member-since date (all hardcoded)
  2. **Summary stats row** — total spent, number of transactions, top category (hardcoded)
  3. **Transaction history table** — list of recent expenses with date, description, category badge, amount (hardcoded rows)
  4. **Category breakdown** — per-category totals displayed as a simple list or progress-bar rows (hardcoded)

## Files to create or change
- `expense-tracker/app.py`: Update the `/profile` route.
- `expense-tracker/templates/profile.html`: Create new template.

## Rules for implementation
- **Authentication**: Only authenticated users can access this page. Use a redirect to `/login` for unauthenticated requests.
- **UI Consistency**: Follow the design patterns established in `landing.html` and `login.html`. Use the custom CSS variables defined in `style.css`.
- **Data Retrieval**: Use `get_user_by_id` from `database/db.py` to fetch user details using the ID stored in the session.
- **Security**: Do not expose the `password_hash` or other sensitive internal database IDs in the HTML.

## Definition of done
- [ ] The `/profile` route is implemented and no longer returns a placeholder string.
- [ ] Unauthenticated users attempting to access `/profile` are redirected to the login page.
- [ ] The `profile.html` template is created and correctly displays the logged-in user's name and email.
- [ ] The page layout is responsive and maintains visual consistency with the rest of the app.
- [ ] Verified that the user data displayed matches the record in the SQLite database.
