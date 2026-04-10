from __future__ import annotations

import io
import os
from datetime import datetime
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import matplotlib
from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

import db
from security import hash_pin, verify_pin


matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


@dataclass(frozen=True)
class StatementFilters:
    start: str = ""
    end: str = ""
    type: str = ""


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = os.environ.get("ATM_SECRET_KEY", "dev-secret-change-me")
    app.config["BANK_DB_PATH"] = os.environ.get("ATM_SQLITE_DB", "bank.db")
    return app


app = create_app()
_conn = db.connect(app.config["BANK_DB_PATH"])
db.init_db(_conn)


def _current_user() -> str | None:
    return session.get("user")

def _theme() -> str:
    theme = session.get("theme", "light")
    return theme if theme in ("light", "dark") else "light"


def _require_login() -> str | None:
    user = _current_user()
    if not user:
        flash("Please log in to continue.", "warning")
        return None
    return user


def _get_user_record(users: Dict[str, Any], username: str) -> Dict[str, Any] | None:
    rec = users.get(username)
    if not isinstance(rec, dict):
        return None
    return rec


def _parse_positive_amount(raw: str) -> float | None:
    try:
        amt = float(raw)
    except (TypeError, ValueError):
        return None
    if not (amt > 0):
        return None
    if amt != amt:  # NaN
        return None
    if amt == float("inf") or amt == float("-inf"):
        return None
    return round(amt, 2)


def _running_balance(start_balance: float, history: List[Dict[str, Any]]) -> List[float]:
    bal = float(start_balance)
    points = [bal]
    for tx in history:
        try:
            bal += float(tx.get("amount", 0))
        except (TypeError, ValueError):
            pass
        points.append(round(bal, 2))
    return points


@app.get("/")
def index():
    if _current_user():
        return redirect(url_for("dashboard"))
    return render_template("index.html", theme=_theme())


@app.get("/register")
def register_get():
    if _current_user():
        return redirect(url_for("dashboard"))
    return render_template("register.html", theme=_theme())


@app.post("/register")
def register_post():
    username = (request.form.get("username") or "").strip()
    pin = (request.form.get("pin") or "").strip()

    if not username:
        flash("Username is required.", "danger")
        return redirect(url_for("register_get"))
    if len(username) < 3 or len(username) > 32:
        flash("Username must be 3–32 characters.", "danger")
        return redirect(url_for("register_get"))
    if not (pin.isdigit() and len(pin) == 4):
        flash("PIN must be exactly 4 digits.", "danger")
        return redirect(url_for("register_get"))

    if db.get_user_by_username(_conn, username):
        flash("That username already exists.", "danger")
        return redirect(url_for("register_get"))

    salt, pin_hash = hash_pin(pin)
    db.create_user(_conn, username, salt, pin_hash)
    flash("Account created. Please log in.", "success")
    return redirect(url_for("login_get"))


@app.get("/login")
def login_get():
    if _current_user():
        return redirect(url_for("dashboard"))
    return render_template("login.html", theme=_theme())


@app.post("/login")
def login_post():
    username = (request.form.get("username") or "").strip()
    pin = (request.form.get("pin") or "").strip()

    user_row = db.get_user_by_username(_conn, username)
    if not user_row:
        flash("Invalid credentials.", "danger")
        return redirect(url_for("login_get"))

    if user_row["status"] != "active":
        flash("Account is disabled.", "danger")
        return redirect(url_for("login_get"))

    if not verify_pin(pin, user_row["pin_salt"], user_row["pin_hash"]):
        flash("Invalid credentials.", "danger")
        return redirect(url_for("login_get"))

    session["user"] = username
    flash("Welcome back.", "success")
    return redirect(url_for("dashboard"))

@app.post("/theme")
def set_theme():
    desired = (request.form.get("theme") or "").strip().lower()
    session["theme"] = desired if desired in ("light", "dark") else "light"
    return redirect(request.referrer or url_for("index"))


@app.post("/logout")
def logout():
    session.clear()
    flash("Logged out.", "info")
    return redirect(url_for("index"))


@app.get("/dashboard")
def dashboard():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        session.clear()
        flash("Account not found. Please log in again.", "warning")
        return redirect(url_for("login_get"))

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        session.clear()
        flash("Account not found. Please log in again.", "warning")
        return redirect(url_for("login_get"))

    balance = db.get_balance(_conn, int(acct["id"]))
    rows, _total = db.list_transactions(_conn, int(acct["id"]), limit=25, offset=0)
    history_view = [
        {
            "ts": r["ts"],
            "type": r["type"],
            "amount": float(r["amount"]),
            "counterparty": r["counterparty"],
            "memo": r["memo"],
        }
        for r in rows
    ]

    return render_template(
        "dashboard.html",
        user=user,
        balance=round(balance, 2),
        history=history_view,
        theme=_theme(),
    )

@app.get("/history")
def history():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        page = 1
    page = max(page, 1)
    page_size = 20

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    start = (page - 1) * page_size
    rows, total = db.list_transactions(_conn, int(acct["id"]), limit=page_size, offset=start)
    page_items = [
        {
            "ts": r["ts"],
            "type": r["type"],
            "amount": float(r["amount"]),
            "counterparty": r["counterparty"],
            "memo": r["memo"],
        }
        for r in rows
    ]
    end = start + len(page_items)

    has_prev = page > 1
    has_next = end < total

    return render_template(
        "history.html",
        user=user,
        balance=round(db.get_balance(_conn, int(acct["id"])), 2),
        history=page_items,
        page=page,
        has_prev=has_prev,
        has_next=has_next,
        total=total,
        theme=_theme(),
    )

def _date_to_start_ts(date_yyyy_mm_dd: str) -> str | None:
    s = (date_yyyy_mm_dd or "").strip()
    if not s:
        return None
    # SQLite stores ISO strings; we compare lexicographically.
    # Using day start: YYYY-MM-DDT00:00:00Z
    if len(s) != 10:
        return None
    return f"{s}T00:00:00Z"


def _date_to_end_ts(date_yyyy_mm_dd: str) -> str | None:
    s = (date_yyyy_mm_dd or "").strip()
    if not s:
        return None
    if len(s) != 10:
        return None
    # Day end: YYYY-MM-DDT23:59:59Z
    return f"{s}T23:59:59Z"


@app.get("/statement")
def statement():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    start = (request.args.get("start") or "").strip()
    end = (request.args.get("end") or "").strip()
    tx_type = (request.args.get("type") or "").strip()
    if tx_type == "":
        tx_type = None

    start_ts = _date_to_start_ts(start)
    end_ts = _date_to_end_ts(end)

    rows, _total = db.list_transactions(
        _conn,
        int(acct["id"]),
        limit=5000,
        offset=0,
        start_ts=start_ts,
        end_ts=end_ts,
        tx_type=tx_type,
    )

    view_rows = [
        {
            "ts": r["ts"],
            "type": r["type"],
            "amount": float(r["amount"]),
            "counterparty": r["counterparty"],
            "memo": r["memo"],
        }
        for r in rows
    ]

    pdf_url = url_for("statement_pdf", start=start, end=end, type=(tx_type or ""))

    return render_template(
        "statement.html",
        user=user,
        balance=round(db.get_balance(_conn, int(acct["id"])), 2),
        rows=view_rows,
        filters=StatementFilters(start=start, end=end, type=(tx_type or "")),
        pdf_url=pdf_url,
        theme=_theme(),
    )


@app.get("/statement.pdf")
def statement_pdf():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        return Response(status=404)

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        return Response(status=404)

    start = (request.args.get("start") or "").strip()
    end = (request.args.get("end") or "").strip()
    tx_type = (request.args.get("type") or "").strip() or None

    start_ts = _date_to_start_ts(start)
    end_ts = _date_to_end_ts(end)

    rows, _total = db.list_transactions(
        _conn,
        int(acct["id"]),
        limit=50000,
        offset=0,
        start_ts=start_ts,
        end_ts=end_ts,
        tx_type=tx_type,
    )

    balance = db.get_balance(_conn, int(acct["id"]))

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    left = 18 * mm
    y = height - 18 * mm

    c.setFont("Helvetica-Bold", 14)
    c.drawString(left, y, "Personal Bank of Piyush — Statement")
    y -= 10 * mm

    c.setFont("Helvetica", 10)
    c.drawString(left, y, f"User: {user}")
    y -= 5 * mm
    c.drawString(left, y, f"Generated: {datetime.utcnow().isoformat(timespec='seconds')}Z")
    y -= 5 * mm
    period = f"Period: {start or '...'} to {end or '...'}"
    if tx_type:
        period += f" • Type: {tx_type}"
    c.drawString(left, y, period)
    y -= 8 * mm

    c.setFont("Helvetica-Bold", 11)
    c.drawString(left, y, f"Current Balance: ₹{balance:.2f}")
    y -= 10 * mm

    c.setFont("Helvetica-Bold", 10)
    c.drawString(left, y, "Timestamp (UTC)")
    c.drawString(left + 70 * mm, y, "Type")
    c.drawRightString(width - left, y, "Amount (₹)")
    y -= 5 * mm
    c.line(left, y, width - left, y)
    y -= 6 * mm

    c.setFont("Helvetica", 10)
    for r in rows:
        ts = str(r["ts"])
        ttype = str(r["type"])
        amount_f = float(r["amount"])
        cp = r["counterparty"]
        if cp:
            if ttype == "transfer_out":
                ttype = f"transfer_out → {cp}"
            elif ttype == "transfer_in":
                ttype = f"transfer_in ← {cp}"

        if y < 18 * mm:
            c.showPage()
            y = height - 18 * mm
            c.setFont("Helvetica", 10)

        c.drawString(left, y, ts[:19].replace("T", " "))
        c.drawString(left + 70 * mm, y, ttype)
        c.drawRightString(width - left, y, f"{amount_f:.2f}")
        y -= 6 * mm

    c.showPage()
    c.save()
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", download_name="statement.pdf", as_attachment=True)


@app.post("/deposit")
def deposit():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    amt = _parse_positive_amount(request.form.get("amount") or "")
    if amt is None:
        flash("Enter a valid deposit amount greater than 0.", "danger")
        return redirect(url_for("dashboard"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))
    db.add_transaction(_conn, int(acct["id"]), "deposit", amt)
    flash(f"Deposited ₹{amt:.2f}.", "success")
    return redirect(url_for("dashboard"))


@app.post("/withdraw")
def withdraw():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    amt = _parse_positive_amount(request.form.get("amount") or "")
    if amt is None:
        flash("Enter a valid withdrawal amount greater than 0.", "danger")
        return redirect(url_for("dashboard"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    bal = db.get_balance(_conn, int(acct["id"]))
    if bal < amt:
        flash("Insufficient balance.", "danger")
        return redirect(url_for("dashboard"))

    db.add_transaction(_conn, int(acct["id"]), "withdraw", -amt)
    flash(f"Withdrew ₹{amt:.2f}.", "success")
    return redirect(url_for("dashboard"))

@app.post("/transfer")
def transfer():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    recipient = (request.form.get("recipient") or "").strip()
    memo = (request.form.get("memo") or "").strip() or None
    amt = _parse_positive_amount(request.form.get("amount") or "")
    if amt is None:
        flash("Enter a valid transfer amount greater than 0.", "danger")
        return redirect(url_for("dashboard"))

    if not recipient:
        flash("Recipient username is required.", "danger")
        return redirect(url_for("dashboard"))

    if recipient == user:
        flash("You cannot transfer to yourself.", "danger")
        return redirect(url_for("dashboard"))

    sender_row = db.get_user_by_username(_conn, user)
    recipient_row = db.get_user_by_username(_conn, recipient)
    if not sender_row or not recipient_row:
        flash("Recipient not found.", "danger")
        return redirect(url_for("dashboard"))

    sender_acct = db.get_account_by_user_id(_conn, int(sender_row["id"]))
    recipient_acct = db.get_account_by_user_id(_conn, int(recipient_row["id"]))
    if not sender_acct or not recipient_acct:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    bal = db.get_balance(_conn, int(sender_acct["id"]))
    if bal < amt:
        flash("Insufficient balance.", "danger")
        return redirect(url_for("dashboard"))

    db.create_transfer(_conn, int(sender_acct["id"]), int(recipient_acct["id"]), amt, memo=memo)
    flash(f"Transferred ₹{amt:.2f} to {recipient}.", "success")
    return redirect(url_for("dashboard"))


@app.post("/change-pin")
def change_pin():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    current_pin = (request.form.get("current_pin") or "").strip()
    new_pin = (request.form.get("new_pin") or "").strip()

    if not (new_pin.isdigit() and len(new_pin) == 4):
        flash("New PIN must be exactly 4 digits.", "danger")
        return redirect(url_for("dashboard"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        flash("Account not found.", "danger")
        return redirect(url_for("dashboard"))

    if not verify_pin(current_pin, user_row["pin_salt"], user_row["pin_hash"]):
        flash("Current PIN is incorrect.", "danger")
        return redirect(url_for("dashboard"))

    salt, pin_hash = hash_pin(new_pin)
    _conn.execute("UPDATE users SET pin_salt = ?, pin_hash = ? WHERE id = ?", (salt, pin_hash, int(user_row["id"])))
    _conn.commit()
    flash("PIN updated.", "success")
    return redirect(url_for("dashboard"))

@app.post("/delete-account")
def delete_account():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    pin = (request.form.get("pin") or "").strip()
    confirm = (request.form.get("confirm") or "").strip().lower()
    if confirm not in ("delete", "yes"):
        flash('Type "delete" to confirm account deletion.', "danger")
        return redirect(url_for("history"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        session.clear()
        flash("Account not found.", "warning")
        return redirect(url_for("index"))

    if not verify_pin(pin, user_row["pin_salt"], user_row["pin_hash"]):
        flash("PIN is incorrect.", "danger")
        return redirect(url_for("history"))

    db.delete_user_by_id(_conn, int(user_row["id"]))
    session.clear()
    flash("Account deleted.", "info")
    return redirect(url_for("index"))


@app.get("/graph.png")
def graph_png():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        return Response(status=404)

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        return Response(status=404)

    rows, _total = db.list_transactions(_conn, int(acct["id"]), limit=2000, offset=0)
    # Build series in chronological order for graph
    deltas = list(reversed([float(r["amount"]) for r in rows]))
    series = [0.0]
    bal = 0.0
    for d in deltas:
        bal = round(bal + d, 2)
        series.append(bal)

    fig = plt.figure(figsize=(7.5, 2.6), dpi=150)
    ax = fig.add_subplot(111)
    ax.plot(series, linewidth=2)
    ax.set_title("Balance over time")
    ax.set_xlabel("Transaction #")
    ax.set_ylabel("₹")
    ax.grid(True, alpha=0.25)
    ax.set_ylim(bottom=min(series) - 10 if series else 0)

    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", transparent=False)
    plt.close(fig)
    buf.seek(0)

    return send_file(buf, mimetype="image/png", download_name="graph.png")


@app.get("/history.pdf")
def history_pdf():
    user = _require_login()
    if not user:
        return redirect(url_for("login_get"))

    user_row = db.get_user_by_username(_conn, user)
    if not user_row:
        return Response(status=404)

    acct = db.get_account_by_user_id(_conn, int(user_row["id"]))
    if not acct:
        return Response(status=404)

    balance = db.get_balance(_conn, int(acct["id"]))
    rows, _total = db.list_transactions(_conn, int(acct["id"]), limit=5000, offset=0)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    left = 18 * mm
    y = height - 18 * mm

    c.setFont("Helvetica-Bold", 14)
    c.drawString(left, y, "Personal Bank of Piyush — Transaction History")
    y -= 10 * mm

    c.setFont("Helvetica", 10)
    c.drawString(left, y, f"User: {user}")
    y -= 5 * mm
    c.drawString(left, y, f"Generated: {datetime.utcnow().isoformat(timespec='seconds')}Z")
    y -= 8 * mm

    c.setFont("Helvetica-Bold", 11)
    c.drawString(left, y, f"Current Balance: ₹{balance:.2f}")
    y -= 10 * mm

    c.setFont("Helvetica-Bold", 10)
    c.drawString(left, y, "Timestamp (UTC)")
    c.drawString(left + 70 * mm, y, "Type")
    c.drawRightString(width - left, y, "Amount (₹)")
    y -= 5 * mm
    c.line(left, y, width - left, y)
    y -= 6 * mm

    c.setFont("Helvetica", 10)
    for r in rows:
        ts = str(r["ts"])
        ttype = str(r["type"])
        amount_f = float(r["amount"])
        cp = r["counterparty"]
        if cp:
            if ttype == "transfer_out":
                ttype = f"transfer_out → {cp}"
            elif ttype == "transfer_in":
                ttype = f"transfer_in ← {cp}"

        if y < 18 * mm:
            c.showPage()
            y = height - 18 * mm
            c.setFont("Helvetica", 10)

        c.drawString(left, y, ts[:19].replace("T", " "))
        c.drawString(left + 70 * mm, y, ttype)
        c.drawRightString(width - left, y, f"{amount_f:.2f}")
        y -= 6 * mm

    c.showPage()
    c.save()
    buf.seek(0)
    return send_file(buf, mimetype="application/pdf", download_name="history.pdf", as_attachment=True)


if __name__ == "__main__":
    # Run without the reloader to avoid multiple processes
    # that can be confusing in some Windows terminal setups.
    app.run(debug=False, use_reloader=False)

