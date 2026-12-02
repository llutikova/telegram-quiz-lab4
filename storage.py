import sqlite3
from contextlib import closing
from pathlib import Path


DATABASE = Path(__file__).with_name("quiz.sqlite3")


class Storage:
    def __init__(self, path=DATABASE):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS players (
                    user_id INTEGER PRIMARY KEY,
                    difficulty TEXT NOT NULL DEFAULT 'easy',
                    correct INTEGER NOT NULL DEFAULT 0,
                    total INTEGER NOT NULL DEFAULT 0
                )
            """)

    def profile(self, user_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT difficulty, correct, total FROM players WHERE user_id = ?", (user_id,)
            ).fetchone()
        return row or ("easy", 0, 0)

    def save_difficulty(self, user_id, difficulty):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                INSERT INTO players (user_id, difficulty) VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET difficulty = excluded.difficulty
            """, (user_id, difficulty))

    def record(self, user_id, correct):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                INSERT INTO players (user_id, correct, total) VALUES (?, ?, 1)
                ON CONFLICT(user_id) DO UPDATE SET
                    correct = players.correct + excluded.correct, total = players.total + 1
            """, (user_id, int(correct)))
