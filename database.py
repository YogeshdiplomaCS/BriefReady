"""Storage layer. MySQL when configured, otherwise a local SQLite file.

Tables: requests, points, briefs, questions. Every query is parameterised.
Saved briefs are reopened with a long random token and are never listed.
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from typing import Any, Dict, List, Optional

from models import Point, get_setting

SQLITE_PATH = "briefready.db"


class Store:
    def __init__(self) -> None:
        self.backend = "sqlite"
        self.warning = ""
        self._mysql = None
        host = get_setting("MYSQL_HOST")
        if host:
            try:
                import mysql.connector
                self._mysql = mysql.connector
                self._cfg = dict(
                    host=host,
                    port=int(get_setting("MYSQL_PORT", "3306")),
                    user=get_setting("MYSQL_USER", "root"),
                    password=get_setting("MYSQL_PASSWORD", ""),
                    database=get_setting("MYSQL_DATABASE", "briefready"),
                    connection_timeout=10,
                )
                self._mysql.connect(**self._cfg).close()   # test the connection
                self.backend = "mysql"
            except Exception as exc:
                self._mysql = None
                self.warning = (f"MySQL is configured but unreachable ({type(exc).__name__}). "
                                "Using a local SQLite file instead.")
        self._init_schema()

    # -- connection helpers -------------------------------------------------
    def _connect(self):
        if self.backend == "mysql":
            return self._mysql.connect(**self._cfg)
        conn = sqlite3.connect(SQLITE_PATH)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.backend == "mysql" else sql

    def _run(self, work):
        conn = self._connect()
        try:
            cur = conn.cursor()
            result = work(cur)
            conn.commit()
            return result
        finally:
            conn.close()

    # -- schema ---------------------------------------------------------------
    def _init_schema(self) -> None:
        mysql = self.backend == "mysql"
        pk = "INT AUTO_INCREMENT PRIMARY KEY" if mysql else "INTEGER PRIMARY KEY AUTOINCREMENT"
        big = "MEDIUMTEXT" if mysql else "TEXT"
        tail = " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4" if mysql else ""
        statements = [
            f"CREATE TABLE IF NOT EXISTS requests (id {pk}, public_token VARCHAR(64) NOT NULL UNIQUE, "
            f"original_text {big} NOT NULL, mode VARCHAR(20) NOT NULL, dismissed TEXT, "
            f"created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP){tail}",
            f"CREATE TABLE IF NOT EXISTS points (id {pk}, request_id INT NOT NULL, uid VARCHAR(16), "
            f"category VARCHAR(40), label VARCHAR(12), detail TEXT, quotes TEXT, source VARCHAR(20), "
            f"question TEXT, rank_no INT, note TEXT, "
            f"FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE){tail}",
            f"CREATE TABLE IF NOT EXISTS briefs (id {pk}, request_id INT NOT NULL, content {big}, "
            f"updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, "
            f"FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE){tail}",
            f"CREATE TABLE IF NOT EXISTS questions (id {pk}, request_id INT NOT NULL, question TEXT, "
            f"priority VARCHAR(10), included INT, position_no INT, "
            f"FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE){tail}",
        ]

        def work(cur):
            for s in statements:
                cur.execute(s)
        self._run(work)

    # -- public API -----------------------------------------------------------
    def save(self, token: Optional[str], original: str, mode: str, points: List[Point],
             brief: str, questions: List[Dict[str, Any]], dismissed: List[str]) -> str:
        token = token or secrets.token_urlsafe(16)

        def work(cur):
            cur.execute(self._sql("SELECT id FROM requests WHERE public_token = ?"), (token,))
            row = cur.fetchone()
            if row:
                rid = row[0]
                cur.execute(self._sql(
                    "UPDATE requests SET original_text = ?, mode = ?, dismissed = ? WHERE id = ?"),
                    (original, mode, json.dumps(dismissed), rid))
                for table in ("points", "briefs", "questions"):
                    cur.execute(self._sql(f"DELETE FROM {table} WHERE request_id = ?"), (rid,))
            else:
                cur.execute(self._sql(
                    "INSERT INTO requests (public_token, original_text, mode, dismissed) "
                    "VALUES (?, ?, ?, ?)"), (token, original, mode, json.dumps(dismissed)))
                rid = cur.lastrowid
            for p in points:
                cur.execute(self._sql(
                    "INSERT INTO points (request_id, uid, category, label, detail, quotes, source, "
                    "question, rank_no, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"),
                    (rid, p.uid, p.category, p.label, p.text, json.dumps(p.quotes), p.source,
                     p.question, p.rank, p.note))
            cur.execute(self._sql("INSERT INTO briefs (request_id, content) VALUES (?, ?)"),
                        (rid, brief))
            for i, q in enumerate(questions):
                cur.execute(self._sql(
                    "INSERT INTO questions (request_id, question, priority, included, position_no) "
                    "VALUES (?, ?, ?, ?, ?)"),
                    (rid, q["Question"], q["Priority"], 1 if q["Include"] else 0, i))
        self._run(work)
        return token

    def load(self, token: str) -> Optional[Dict[str, Any]]:
        def work(cur):
            cur.execute(self._sql(
                "SELECT id, original_text, mode, dismissed FROM requests WHERE public_token = ?"),
                (token,))
            req = cur.fetchone()
            if not req:
                return None
            rid = req[0]
            cur.execute(self._sql(
                "SELECT uid, category, label, detail, quotes, source, question, rank_no, note "
                "FROM points WHERE request_id = ? ORDER BY id"), (rid,))
            points = [Point(uid=r[0], category=r[1], label=r[2], text=r[3],
                            quotes=json.loads(r[4] or "[]"), source=r[5], question=r[6],
                            rank=r[7] or 2, note=r[8] or "") for r in cur.fetchall()]
            cur.execute(self._sql("SELECT content FROM briefs WHERE request_id = ?"), (rid,))
            b = cur.fetchone()
            cur.execute(self._sql(
                "SELECT question, priority, included FROM questions WHERE request_id = ? "
                "ORDER BY position_no"), (rid,))
            questions = [{"Include": bool(r[2]), "Priority": r[1], "Question": r[0]}
                         for r in cur.fetchall()]
            return {"original": req[1], "mode": req[2],
                    "dismissed": json.loads(req[3] or "[]"), "points": points,
                    "brief": b[0] if b else "", "questions": questions}
        return self._run(work)

    def delete(self, token: str) -> bool:
        def work(cur):
            cur.execute(self._sql("DELETE FROM requests WHERE public_token = ?"), (token,))
            return cur.rowcount > 0
        return self._run(work)