"""
SQLite storage: one profile and one conversation state per device (the keychain sends its MAC address as its id),
plus a translation cache. Standard library only.

Privacy: a short history (what was said and answered) is kept per device unless AACHARYA_HISTORY=0; the full agent trace is
stored only when AACHARYA_LOG_TURNS=1. Everything of a device, history included, is erased by delete_profile().
On hosts with an ephemeral disk (Render free, HF Spaces) point AACHARYA_DB at a persistent volume.
"""
import json
import sqlite3
import threading
import time


class Store:
    def __init__(self, path: str = ":memory:", log_turns: bool = False, keep_history: bool = False, history_max: int = 500):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.log_turns = log_turns
        self.keep_history = keep_history
        self.history_max = history_max
        with self.lock:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (device_id TEXT PRIMARY KEY, data TEXT, updated REAL);
                CREATE TABLE IF NOT EXISTS sessions (device_id TEXT PRIMARY KEY, data TEXT, updated REAL);
                CREATE TABLE IF NOT EXISTS translations (key TEXT PRIMARY KEY, text TEXT);
                CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT, ts REAL,
                    user_text TEXT, reply_text TEXT, kind TEXT, lang TEXT, trace TEXT);
                CREATE INDEX IF NOT EXISTS turns_by_device ON turns(device_id, id);
            """)
            self.db.commit()

    # ------------------------------------------------------------------ generic json rows
    def _get(self, table, device_id):
        with self.lock:
            row = self.db.execute(f"SELECT data FROM {table} WHERE device_id=?", (device_id,)).fetchone()
        return json.loads(row[0]) if row and row[0] else {}

    def _put(self, table, device_id, data):
        with self.lock:
            self.db.execute(f"INSERT INTO {table}(device_id, data, updated) VALUES(?,?,?) "
                            f"ON CONFLICT(device_id) DO UPDATE SET data=excluded.data, updated=excluded.updated",
                            (device_id, json.dumps(data, ensure_ascii=False), time.time()))
            self.db.commit()

    # ------------------------------------------------------------------ profile and session
    def get_profile(self, device_id):
        return self._get("profiles", device_id)

    def save_profile(self, device_id, profile):
        self._put("profiles", device_id, profile)

    def update_profile(self, device_id, **fields):
        p = self.get_profile(device_id)
        p.update(fields)
        self.save_profile(device_id, p)
        return p

    def get_session(self, device_id):
        return self._get("sessions", device_id)

    def save_session(self, device_id, session):
        self._put("sessions", device_id, session)

    def delete_profile(self, device_id):
        with self.lock:
            for t in ("profiles", "sessions"):
                self.db.execute(f"DELETE FROM {t} WHERE device_id=?", (device_id,))
            self.db.execute("DELETE FROM turns WHERE device_id=?", (device_id,))
            self.db.commit()

    # ------------------------------------------------------------------ translation cache
    def get_translation(self, key):
        with self.lock:
            row = self.db.execute("SELECT text FROM translations WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def put_translation(self, key, text):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO translations(key, text) VALUES(?,?)", (key, text))
            self.db.commit()

    # ------------------------------------------------------------------ conversation history and optional full log
    def log_turn(self, device_id, user_text, reply_text, kind, lang, trace):
        if not (self.log_turns or self.keep_history):
            return
        if not user_text and not self.log_turns:        # silence prompts are not conversation
            return
        with self.lock:
            self.db.execute("INSERT INTO turns(device_id, ts, user_text, reply_text, kind, lang, trace) VALUES(?,?,?,?,?,?,?)",
                            (device_id, time.time(), user_text, reply_text, kind, lang,
                             json.dumps(trace, ensure_ascii=False) if self.log_turns else ""))
            if self.history_max > 0:
                # Find the newest turn that is past the cap for THIS device and delete everything older. With the
                # index below this costs a seek, not a scan: an earlier version used "id NOT IN (SELECT ...)", which
                # read the whole table on every single turn and made the server slower the more people used it.
                cut = self.db.execute("SELECT id FROM turns WHERE device_id=? ORDER BY id DESC LIMIT 1 OFFSET ?",
                                      (device_id, self.history_max)).fetchone()
                if cut:
                    self.db.execute("DELETE FROM turns WHERE device_id=? AND id<=?", (device_id, cut[0]))
            self.db.commit()

    def history(self, device_id, limit=30):
        """The last `limit` turns of a device, oldest first."""
        with self.lock:
            rows = self.db.execute("SELECT ts, user_text, reply_text, kind, lang FROM turns WHERE device_id=? "
                                   "ORDER BY id DESC LIMIT ?", (device_id, max(1, min(int(limit), 200)))).fetchall()
        return [{"ts": r[0], "user_text": r[1], "reply_text": r[2], "kind": r[3], "lang": r[4]} for r in reversed(rows)]

    def stats(self):
        with self.lock:
            return {
                "profiles": self.db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0],
                "turns_logged": self.db.execute("SELECT COUNT(*) FROM turns").fetchone()[0],
            }
