import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from translations import translate


class DrawDatabase:
    def __init__(self, db_path, photo_dir):
        self.db_path = Path(db_path)
        self.photo_dir = Path(photo_dir)
        self.photo_dir.mkdir(exist_ok=True)

    @contextmanager
    def _connect(self):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def initialize(self):
        with self._connect() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS participants (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    photo_path TEXT,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS winners (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    participant_id TEXT NOT NULL,
                    participant_name TEXT NOT NULL,
                    photo_path TEXT,
                    drawn_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def get_participants(self, active_only=True):
        with self._connect() as con:
            if active_only:
                return con.execute("SELECT * FROM participants WHERE active=1 ORDER BY name COLLATE NOCASE").fetchall()
            return con.execute("SELECT * FROM participants ORDER BY name COLLATE NOCASE").fetchall()

    def get_participant(self, participant_id):
        with self._connect() as con:
            return con.execute("SELECT * FROM participants WHERE id=?", (participant_id,)).fetchone()

    def add_participant(self, name, uploaded_photo, language="en"):
        name = name.strip()
        if not name:
            return False, translate("name_required", language)
        photo_path = None
        if uploaded_photo is not None:
            suffix = Path(uploaded_photo.name).suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
                return False, translate("invalid_photo", language)
            photo_path = str(self.photo_dir / f"{uuid.uuid4().hex}{suffix}")
            with open(photo_path, "wb") as f:
                f.write(uploaded_photo.getbuffer())
        with self._connect() as con:
            con.execute(
                "INSERT INTO participants (id, name, photo_path) VALUES (?, ?, ?)",
                (uuid.uuid4().hex, name, photo_path),
            )
        return True, translate("participant_added", language, name=name)

    def get_winners(self):
        with self._connect() as con:
            return con.execute("SELECT * FROM winners ORDER BY drawn_at DESC, id DESC").fetchall()

    def confirm_winner(self, participant):
        with self._connect() as con:
            con.execute(
                "INSERT INTO winners (participant_id, participant_name, photo_path) VALUES (?, ?, ?)",
                (participant["id"], participant["name"], participant["photo_path"]),
            )
            con.execute("UPDATE participants SET active=0 WHERE id=?", (participant["id"],))

    def remove_participant(self, participant_id):
        with self._connect() as con:
            con.execute("UPDATE participants SET active=0 WHERE id=?", (participant_id,))

    def restore_participant(self, participant_id):
        with self._connect() as con:
            con.execute("UPDATE participants SET active=1 WHERE id=?", (participant_id,))

    def reset_eligibility(self):
        with self._connect() as con:
            con.execute("UPDATE participants SET active=1")

    def clear_winner_history(self):
        with self._connect() as con:
            con.execute("DELETE FROM winners")
