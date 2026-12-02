import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.error import URLError

from bot import QuizBot, build_application, main
from quiz import load_questions, read_questions
from storage import Storage


class QuizTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.csv_bytes = Path(__file__).with_name("questions.csv").read_bytes()
        self.questions = read_questions(io.StringIO(self.csv_bytes.decode("utf-8")))

    def test_api_download_uses_the_same_csv(self):
        with patch("quiz.urlopen", return_value=io.BytesIO(self.csv_bytes)) as urlopen:
            questions = load_questions()
        request = urlopen.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/contents/questions.csv"))
        self.assertEqual(request.get_header("Accept"), "application/vnd.github.raw+json")
        self.assertEqual(questions, self.questions)
        self.assertEqual({key: len(rows) for key, rows in questions.items()},
                         {"easy": 12, "medium": 12, "hard": 12})

    def test_api_failure_explains_why_bot_cannot_start(self):
        with patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "123:test"}):
            with patch("quiz.urlopen", side_effect=URLError("network unavailable")):
                with self.assertRaisesRegex(SystemExit, "Не удалось загрузить questions.csv"):
                    main()

    async def test_only_buttons_count_and_skip_leaves_score(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Storage(Path(directory) / "test.sqlite3")
            bot = QuizBot(self.questions, db)
            user = SimpleNamespace(id=1)
            sent_message = SimpleNamespace(message_id=10)
            message = SimpleNamespace(reply_text=AsyncMock(return_value=sent_message))
            update = SimpleNamespace(effective_user=user, effective_message=message)
            context = SimpleNamespace(user_data={})
            await bot.ask(update, context)
            message_id, question, options = context.user_data["active"]
            self.assertEqual(message_id, sent_message.message_id)
            keyboard = message.reply_text.await_args.kwargs["reply_markup"].inline_keyboard
            self.assertEqual(len(keyboard), 4)
            self.assertCountEqual(options, [question.answer, *question.wrong])

            message.text = question.answer
            await bot.text_message(update, context)
            self.assertEqual(db.profile(1), ("easy", 0, 0))
            message.reply_text.assert_awaited_with("Выбери ответ кнопкой под вопросом.")

            data = f"answer:{options.index(question.answer)}"
            update.callback_query = SimpleNamespace(
                data=data, message=SimpleNamespace(message_id=9), answer=AsyncMock()
            )
            await bot.button_answer(update, context)
            self.assertEqual(db.profile(1), ("easy", 0, 0))
            update.callback_query.message = sent_message
            await bot.button_answer(update, context)
            await bot.button_answer(update, context)
            update.callback_query.answer.assert_awaited_with("Этот вопрос уже закрыт.")
            await bot.ask(update, context)
            await bot.skip(update, context)
            self.assertEqual(db.profile(1), ("easy", 1, 1))

    def test_existing_users_keep_their_difficulty_and_score(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.sqlite3"
            connection = sqlite3.connect(path)
            with connection:
                connection.execute("""
                    CREATE TABLE players (
                        user_id INTEGER PRIMARY KEY,
                        difficulty TEXT NOT NULL DEFAULT 'easy',
                        mode TEXT NOT NULL DEFAULT 'choice',
                        correct INTEGER NOT NULL DEFAULT 0,
                        total INTEGER NOT NULL DEFAULT 0
                    )
                """)
                connection.execute("INSERT INTO players VALUES (1, 'hard', 'open', 2, 3)")
            connection.close()

            storage = Storage(path)
            self.assertEqual(storage.profile(1), ("hard", 2, 3))
            storage.save_difficulty(1, "medium")
            storage.save_difficulty(2, "hard")
            storage.record(1, True)
            self.assertEqual(Storage(path).profile(1), ("medium", 3, 4))
            self.assertEqual(Storage(path).profile(2), ("hard", 0, 0))

    def test_application_has_no_open_question_command(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Storage(Path(directory) / "test.sqlite3")
            app = build_application("123:test", self.questions, db)
            commands = set().union(*(getattr(handler, "commands", ()) for handler in app.handlers[0]))
        self.assertEqual(commands, {"start", "help", "quiz", "settings", "skip", "stats"})


if __name__ == "__main__":
    unittest.main()
