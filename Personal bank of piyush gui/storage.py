from __future__ import annotations

import json
import os
import tempfile
from typing import Any, Dict


DEFAULT_DB_FILE = "users.json"


def _ensure_db_exists(path: str) -> None:
    if os.path.exists(path):
        return
    atomic_write_json(path, {})


def load_users(path: str = DEFAULT_DB_FILE) -> Dict[str, Any]:
    _ensure_db_exists(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
        return data
    except json.JSONDecodeError:
        # Corrupted/partial file. Prefer starting clean over crashing.
        return {}


def atomic_write_json(path: str, data: Any) -> None:
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)

    fd, tmp_path = tempfile.mkstemp(prefix=".users_", suffix=".json", dir=directory, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass


def save_users(data: Dict[str, Any], path: str = DEFAULT_DB_FILE) -> None:
    atomic_write_json(path, data)

