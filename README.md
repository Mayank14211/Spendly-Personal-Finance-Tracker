# Spendly

**Track every rupee. Own your finances.**

Spendly is a personal expense tracker that runs in your browser. Record what you spend, see which categories your money goes to, and check any period you like.

It runs on your own computer, and your data stays in a single file there.

## Features

- **Your own account:** register and sign in with an email and password. You only see your own expenses.
- **Add, edit and delete expenses:** each has an amount, category, date and optional description. You confirm before anything is deleted.
- **Spending summary:** see your total spent, this month's spending, number of transactions and top category.
- **Category breakdown:** see what share of your spending goes to each category.
- **Date filter:** choose this month, the last 30 or 90 days, all time, or your own dates.

The categories are Food, Transport, Bills, Health, Entertainment, Shopping and Other. Amounts are in Indian rupees (₹).

## Getting started

You need [Python](https://www.python.org/downloads/) 3.9 or later and [Git](https://git-scm.com/downloads).

**1. Download the project**

```bash
git clone https://github.com/Mayank14211/Spendly-Personal-Finance-Tracker.git
cd Spendly-Personal-Finance-Tracker/expense-tracker
```

**2. Create and activate a virtual environment**

Windows (PowerShell):

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
```

macOS or Linux:

```bash
python3 -m venv venv
source venv/bin/activate
```

**3. Install the requirements and start Spendly**

```bash
pip install -r requirements.txt
python app.py
```

**4. Open <http://127.0.0.1:5001> in your browser**

The database is created the first time you start the app. To stop Spendly, press `Ctrl+C` in the terminal.

To start it again later, open a terminal in the `expense-tracker` folder, activate the virtual environment, and run `python app.py`.

## Try the demo account

A new database includes a demo account with eight sample expenses from April 2026:

| Email | Password |
|---|---|
| `demo@spendly.com` | `demo123` |

This login is public, so don't use it for your own expenses. Create your own account instead.

## Using Spendly

1. Click **Get started** and create an account. Your password needs at least 8 characters.
2. Sign in. Your profile page opens.
3. Click **Add expense**, fill in the form and save.
4. Use **Edit** or **Delete** next to an expense to correct or remove it.
5. Use the date filter near the top of the page to look at a specific period.

Good to know:

- The profile page lists your five most recent expenses. Choose a date filter to list every expense in that period.
- An expense can be up to ₹10,000,000, with at most 2 decimal places, and can't be dated in the future.
- Descriptions can be up to 200 characters.
- Deleting an expense is permanent.

## Your data

- Everything is stored in `spendly.db`, in the main project folder (the one that contains `expense-tracker`).
- **To back up your data,** stop Spendly and copy that file somewhere safe.
- Passwords are stored as secure hashes. Names, emails and expenses are not encrypted, so anyone who can open the file can read them.
- Pages load fonts and some images from the internet. Your expenses are not sent anywhere.

## Current limitations

- **Use it only on your own computer.** Spendly is a learning project and isn't ready to be put online. It runs in debug mode, uses a built-in secret key, and has no CSRF protection.
- You can't reset a forgotten password, or change or delete your account, from within the app.
- The **View All**, **Upgrade** and **Help & Settings** links don't do anything yet, and the "See how it works" video is a placeholder.
- The budget figures on the home page are only an illustration. Spendly doesn't have budgets.

## Troubleshooting

| Problem | What to try |
|---|---|
| `python` is not recognized | Install Python, and on Windows select "Add Python to PATH". On macOS or Linux, use `python3`. |
| PowerShell won't run `Activate.ps1` | Run `Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate again. This lasts only until you close that window. |
| `No module named 'flask'` | Activate the virtual environment, then run `pip install -r requirements.txt`. |
| Port 5001 is already in use | Close the other program using it, or change `port=5001` on the last line of `app.py`. |

## For developers

Spendly uses Python, Flask, SQLite, and plain HTML, CSS and JavaScript.

```
expense-tracker/
├── app.py             # Pages and form handling
├── database/db.py     # Database tables and queries
├── templates/         # HTML pages
├── static/            # CSS and JavaScript
├── tests/             # Automated tests
└── requirements.txt   # Python packages
```

To run the tests, use this command from the `expense-tracker` folder. They use a temporary database, so your data isn't touched.

```bash
python -m pytest
```

Each feature was planned in a short spec, which you can read in [`.claude/specs`](.claude/specs).
