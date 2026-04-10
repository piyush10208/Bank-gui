# Personal Bank of Piyush (Web)

Web version of your Tkinter ATM project, upgraded into **Personal Bank of Piyush** with **Python + Flask** and a professional UI.

## Features
- Register / Login with **4-digit PIN (hashed)**
- Deposit / Withdraw (validation prevents negative/invalid amounts)
- Change PIN (requires current PIN)
- Recent transactions
- Full history page (`/history`) + pagination
- Delete account (PIN-confirmed)
- Dark mode toggle
- Balance graph (`/graph.png`)
- PDF export (`/history.pdf`)
- Data stored locally in **SQLite** (`bank.db`) using a **transaction ledger**

## Run locally (Windows / PowerShell)

1) Create & activate a virtual environment:

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2) Install dependencies:

```bash
pip install -r requirements.txt
```

3) Start the server:

```bash
python app.py
```

Then open `http://127.0.0.1:5000/` in your browser.

## Quick links
- Dashboard: `http://127.0.0.1:5000/dashboard`
- Full history: `http://127.0.0.1:5000/history`
- Statement: `http://127.0.0.1:5000/statement`
- PDF export: `http://127.0.0.1:5000/history.pdf`

## Notes
- **Change the secret key for real use**:
  - Set an environment variable `ATM_SECRET_KEY` to a long random string.
- SQLite DB path can be changed via `ATM_SQLITE_DB` (defaults to `bank.db`).

## Migrate from older `users.json` (optional)
If you have existing accounts in `users.json`, migrate them into SQLite:

```bash
python migrate_json_to_sqlite.py --json users.json --sqlite bank.db
```

