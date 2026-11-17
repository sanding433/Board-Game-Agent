"""Experiment metadata in SQLite. Action traces stay in a separate JSONL file."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path


SCHEMA = 1


class Store:
    def __init__(self, run_dir: Path) -> None:
        self.run_dir = run_dir
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = run_dir / "meta.sqlite"
        self.trace_path = run_dir / "actions.jsonl"
        self._db = sqlite3.connect(self.db_path)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(
            """
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS games (
                game_index INTEGER PRIMARY KEY,
                game_id TEXT,
                seed INTEGER NOT NULL,
                seating TEXT NOT NULL,
                status TEXT NOT NULL,
                error TEXT,
                result TEXT,
                steps INTEGER,
                started TEXT,
                finished TEXT
            );
            """
        )
        columns = [row[1] for row in self._db.execute("PRAGMA table_info(games)")]
        if "game_id" not in columns:
            self._db.execute("ALTER TABLE games ADD COLUMN game_id TEXT")
            self._db.commit()

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def get_meta(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return None if row is None else row[0]

    def set_meta(self, key: str, value: str) -> None:
        self._db.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self._db.commit()

    def init_run(self, payload: dict) -> None:
        self.set_meta("schema", str(SCHEMA))
        self.set_meta("run", json.dumps(payload, ensure_ascii=False))

    def update_run(self, **fields) -> None:
        payload = json.loads(self.get_meta("run") or "{}")
        payload.update(fields)
        self.set_meta("run", json.dumps(payload, ensure_ascii=False))

    def game_status(self, game_index: int) -> str | None:
        row = self._db.execute("SELECT status FROM games WHERE game_index = ?", (game_index,)).fetchone()
        return None if row is None else row[0]

    def begin_game(self, game_index: int, game_id: str, seed: int, seating: list[dict], started: str) -> None:
        self._drop_trace(game_index)
        self._db.execute(
            """
            INSERT INTO games(game_index, game_id, seed, seating, status, error, result, steps, started, finished)
            VALUES(?, ?, ?, ?, 'running', NULL, NULL, NULL, ?, NULL)
            ON CONFLICT(game_index) DO UPDATE SET
                game_id = excluded.game_id,
                seed = excluded.seed,
                seating = excluded.seating,
                status = 'running',
                error = NULL,
                result = NULL,
                steps = NULL,
                started = excluded.started,
                finished = NULL
            """,
            (game_index, game_id, seed, json.dumps(seating, ensure_ascii=False), started),
        )
        self._db.commit()

    def finish_game(self, game_index: int, status: str, steps: int, result: dict | None, error: str | None, finished: str) -> None:
        self._db.execute(
            """
            UPDATE games
            SET status = ?, steps = ?, result = ?, error = ?, finished = ?
            WHERE game_index = ?
            """,
            (
                status,
                steps,
                None if result is None else json.dumps(result, ensure_ascii=False),
                error,
                finished,
                game_index,
            ),
        )
        self._db.commit()

    def append_action(self, record: dict) -> None:
        with self.trace_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def games(self) -> list[dict]:
        rows = self._db.execute(
            "SELECT game_index, game_id, seed, seating, status, error, result, steps, started, finished FROM games ORDER BY game_index"
        ).fetchall()
        found = []
        for row in rows:
            found.append(
                {
                    "game_index": row[0],
                    "game_id": row[1],
                    "seed": row[2],
                    "seating": json.loads(row[3]),
                    "status": row[4],
                    "error": row[5],
                    "result": None if row[6] is None else json.loads(row[6]),
                    "steps": row[7],
                    "started": row[8],
                    "finished": row[9],
                }
            )
        return found

    def actions(self) -> list[dict]:
        if not self.trace_path.exists():
            return []
        records = []
        for line in self.trace_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
        return records

    def _drop_trace(self, game_index: int) -> None:
        if not self.trace_path.exists():
            return
        kept = [record for record in self.actions() if record["game_index"] != game_index]
        text = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in kept)
        self.trace_path.write_text(text, encoding="utf-8")
