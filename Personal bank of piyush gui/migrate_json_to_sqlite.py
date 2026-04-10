from __future__ import annotations

import argparse
from typing import Any, Dict

import db
from storage import load_users


def migrate(json_path: str, sqlite_path: str) -> None:
    conn = db.connect(sqlite_path)
    db.init_db(conn)

    users: Dict[str, Any] = load_users(json_path)
    if not users:
        print(f"No users found in {json_path!r}. Nothing to migrate.")
        return

    migrated = 0
    skipped = 0

    for username, rec in users.items():
        if not isinstance(rec, dict):
            skipped += 1
            continue

        if db.get_user_by_username(conn, username):
            print(f"Skip {username!r}: already exists in SQLite.")
            skipped += 1
            continue

        pin_salt = rec.get("pin_salt")
        pin_hash = rec.get("pin_hash")
        if not (isinstance(pin_salt, str) and isinstance(pin_hash, str) and pin_salt and pin_hash):
            print(f"Skip {username!r}: missing hashed PIN fields (pin_salt/pin_hash).")
            skipped += 1
            continue

        user_id = db.create_user(conn, username, pin_salt, pin_hash)
        acct = db.get_account_by_user_id(conn, user_id)
        if not acct:
            print(f"Skip {username!r}: failed to create account.")
            skipped += 1
            continue

        history = rec.get("history", [])
        if not isinstance(history, list):
            history = []

        # Old format could be strings like "+100.0" / "-50.0" or dicts with amount.
        for item in history:
            amt = None
            tx_type = "migrated"
            ts = None

            if isinstance(item, str):
                try:
                    amt = float(item)
                except ValueError:
                    amt = None
            elif isinstance(item, dict):
                ts = item.get("ts")
                tx_type = str(item.get("type", "migrated"))
                try:
                    amt = float(item.get("amount", 0))
                except (TypeError, ValueError):
                    amt = None

            if amt is None:
                continue

            db.add_transaction(conn, int(acct["id"]), tx_type, float(amt), ts=ts)

        migrated += 1

    print(f"Migration complete. Migrated users: {migrated}, skipped: {skipped}.")


def main() -> None:
    p = argparse.ArgumentParser(description="Migrate users.json data into SQLite bank.db")
    p.add_argument("--json", default="users.json", help="Path to users.json")
    p.add_argument("--sqlite", default="bank.db", help="Path to SQLite db (bank.db)")
    args = p.parse_args()
    migrate(args.json, args.sqlite)


if __name__ == "__main__":
    main()

