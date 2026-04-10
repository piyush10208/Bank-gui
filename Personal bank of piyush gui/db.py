from __future__ import annotations

import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  pin_salt TEXT NOT NULL,
  pin_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS accounts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL UNIQUE,
  account_no TEXT NOT NULL UNIQUE,
  currency TEXT NOT NULL DEFAULT 'INR',
  created_at TEXT NOT NULL,
  FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS transfers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_account_id INTEGER NOT NULL,
  to_account_id INTEGER NOT NULL,
  ts TEXT NOT NULL,
  amount REAL NOT NULL,
  memo TEXT,
  FOREIGN KEY(from_account_id) REFERENCES accounts(id) ON DELETE CASCADE,
  FOREIGN KEY(to_account_id) REFERENCES accounts(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id INTEGER NOT NULL,
  ts TEXT NOT NULL,
  type TEXT NOT NULL,
  amount REAL NOT NULL,
  counterparty TEXT,
  memo TEXT,
  transfer_id INTEGER,
  FOREIGN KEY(account_id) REFERENCES accounts(id) ON DELETE CASCADE,
  FOREIGN KEY(transfer_id) REFERENCES transfers(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_tx_account_ts ON transactions(account_id, ts);
"""


def utc_now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()


@contextmanager
def tx(conn: sqlite3.Connection) -> Iterator[sqlite3.Cursor]:
    cur = conn.cursor()
    try:
        cur.execute("BEGIN")
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def create_user(conn: sqlite3.Connection, username: str, pin_salt: str, pin_hash: str) -> int:
    created_at = utc_now_iso()
    with tx(conn) as cur:
        cur.execute(
            "INSERT INTO users(username, pin_salt, pin_hash, created_at, status) VALUES (?,?,?,?, 'active')",
            (username, pin_salt, pin_hash, created_at),
        )
        user_id = int(cur.lastrowid)

        account_no = "PBOP-" + secrets.token_hex(6).upper()
        cur.execute(
            "INSERT INTO accounts(user_id, account_no, currency, created_at) VALUES (?,?, 'INR', ?)",
            (user_id, account_no, created_at),
        )
        return user_id


def get_user_by_username(conn: sqlite3.Connection, username: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def get_account_by_user_id(conn: sqlite3.Connection, user_id: int) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM accounts WHERE user_id = ?", (user_id,)).fetchone()


def get_account_by_username(conn: sqlite3.Connection, username: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        """
        SELECT a.* FROM accounts a
        JOIN users u ON u.id = a.user_id
        WHERE u.username = ?
        """,
        (username,),
    ).fetchone()


def get_balance(conn: sqlite3.Connection, account_id: int) -> float:
    row = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) AS bal FROM transactions WHERE account_id = ?",
        (account_id,),
    ).fetchone()
    return float(row["bal"] if row else 0.0)


def list_transactions(
    conn: sqlite3.Connection,
    account_id: int,
    limit: int,
    offset: int = 0,
    start_ts: str | None = None,
    end_ts: str | None = None,
    tx_type: str | None = None,
) -> Tuple[List[sqlite3.Row], int]:
    where = ["account_id = ?"]
    params: List[Any] = [account_id]

    if start_ts:
        where.append("ts >= ?")
        params.append(start_ts)
    if end_ts:
        where.append("ts <= ?")
        params.append(end_ts)
    if tx_type:
        where.append("type = ?")
        params.append(tx_type)

    where_sql = " AND ".join(where)
    total_row = conn.execute(f"SELECT COUNT(1) AS c FROM transactions WHERE {where_sql}", tuple(params)).fetchone()
    total = int(total_row["c"] if total_row else 0)

    rows = conn.execute(
        f"""
        SELECT * FROM transactions
        WHERE {where_sql}
        ORDER BY ts DESC, id DESC
        LIMIT ? OFFSET ?
        """,
        tuple(params + [limit, offset]),
    ).fetchall()
    return list(rows), total


def add_transaction(
    conn: sqlite3.Connection,
    account_id: int,
    tx_type: str,
    amount: float,
    *,
    counterparty: str | None = None,
    memo: str | None = None,
    transfer_id: int | None = None,
    ts: str | None = None,
) -> int:
    ts = ts or utc_now_iso()
    with tx(conn) as cur:
        cur.execute(
            """
            INSERT INTO transactions(account_id, ts, type, amount, counterparty, memo, transfer_id)
            VALUES (?,?,?,?,?,?,?)
            """,
            (account_id, ts, tx_type, float(amount), counterparty, memo, transfer_id),
        )
        return int(cur.lastrowid)


def create_transfer(
    conn: sqlite3.Connection,
    from_account_id: int,
    to_account_id: int,
    amount: float,
    *,
    memo: str | None = None,
) -> int:
    ts = utc_now_iso()
    from_user = conn.execute(
        """
        SELECT u.username AS username
        FROM accounts a
        JOIN users u ON u.id = a.user_id
        WHERE a.id = ?
        """,
        (from_account_id,),
    ).fetchone()
    to_user = conn.execute(
        """
        SELECT u.username AS username
        FROM accounts a
        JOIN users u ON u.id = a.user_id
        WHERE a.id = ?
        """,
        (to_account_id,),
    ).fetchone()
    from_username = str(from_user["username"]) if from_user else str(from_account_id)
    to_username = str(to_user["username"]) if to_user else str(to_account_id)

    with tx(conn) as cur:
        cur.execute(
            "INSERT INTO transfers(from_account_id, to_account_id, ts, amount, memo) VALUES (?,?,?,?,?)",
            (from_account_id, to_account_id, ts, float(amount), memo),
        )
        transfer_id = int(cur.lastrowid)
        # ledger entries
        cur.execute(
            """
            INSERT INTO transactions(account_id, ts, type, amount, counterparty, memo, transfer_id)
            VALUES (?,?,?,?,?,?,?)
            """,
            (from_account_id, ts, "transfer_out", -float(amount), to_username, memo, transfer_id),
        )
        cur.execute(
            """
            INSERT INTO transactions(account_id, ts, type, amount, counterparty, memo, transfer_id)
            VALUES (?,?,?,?,?,?,?)
            """,
            (to_account_id, ts, "transfer_in", float(amount), from_username, memo, transfer_id),
        )
        return transfer_id


def delete_user_by_id(conn: sqlite3.Connection, user_id: int) -> None:
    with tx(conn) as cur:
        cur.execute("DELETE FROM users WHERE id = ?", (user_id,))

