# How to Run: Personal Bank of Piyush

This folder contains a Python + Flask web app.

## Requirements
- Python 3.10+ installed
- Internet connection (only for loading Bootstrap/Google Fonts from CDN)

## 1) Download / copy the folder
Copy the whole folder to the other PC (USB/ZIP/Git).

Then open a terminal **inside the folder** (the folder that contains `app.py` and `requirements.txt`).

## 2) Create a virtual environment + install dependencies

### Windows (PowerShell)

```powershell
cd "E:\Atm gui"   # change to your folder path
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If activation is blocked:

```powershell
Set-ExecutionPolicy -Scope Process RemoteSigned
.\.venv\Scripts\Activate.ps1
```

### macOS / Linux (bash/zsh)

```bash
cd "/path/to/Atm gui"   # change to your folder path (quotes are important because of the space)
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 3) Run the server

### Windows / macOS / Linux

```bash
python app.py
```

Open in browser:
- `http://127.0.0.1:5000/`

Useful pages:
- Dashboard: `http://127.0.0.1:5000/dashboard`
- Full history: `http://127.0.0.1:5000/history`
- Statement: `http://127.0.0.1:5000/statement`

Stop the server: press **Ctrl + C** in the terminal.

## Data location (SQLite)
- By default, your data is stored in: `bank.db` (in this folder)
- To change the DB file path:
  - **Windows (PowerShell)**:

```powershell
$env:ATM_SQLITE_DB="C:\somewhere\bank.db"
python app.py
```

  - **macOS/Linux**:

```bash
export ATM_SQLITE_DB="/somewhere/bank.db"
python app.py
```

## Optional: migrate from old `users.json`
If you previously used the older JSON-based version and have users in `users.json`, migrate them into `bank.db`:

```bash
python migrate_json_to_sqlite.py --json users.json --sqlite bank.db
```

## Troubleshooting
- **Browser shows “Not Found” (404)**:
  - Make sure you ran `python app.py` from the correct folder (the one containing `app.py`).
  - Stop any old server (Ctrl+C) and start again.
- **Port 5000 already in use**:
  - Close the other server using port 5000, or change the port by editing `app.py` to `app.run(port=5001, ...)`.
- **pip not found / wrong python**:
  - Use `python -m pip install -r requirements.txt`
  - On macOS/Linux you may need `python3` instead of `python`.

