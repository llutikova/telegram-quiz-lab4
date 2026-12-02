import csv
import logging
import os
import sqlite3

from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import Conflict, InvalidToken, NetworkError, TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from quiz import DIFFICULTIES, choose_question, load_questions
from storage import Storage


HELP = (
    "Квиз. Выбирай ответ кнопкой под вопросом.\n\n"
    "/quiz — получить вопрос\n"
    "/skip — пропустить вопрос и узнать ответ\n"
    "/settings — выбрать сложность\n"
    "/stats — личный счёт\n"
    "/help — эта памятка"
)


class QuizBot:
    def __init__(self, questions, storage):
        self.questions = questions
        self.storage = storage

    async def help(self, update, context):
        await update.effective_message.reply_text(HELP)

    async def settings(self, update, context):
        difficulty, *_ = self.storage.profile(update.effective_user.id)
        keyboard = [[InlineKeyboardButton(label, callback_data=f"set:difficulty:{key}")
                     for key, label in DIFFICULTIES.items()]]
        await update.effective_message.reply_text(
            f"Сложность — {DIFFICULTIES[difficulty]}",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )

    async def save_setting(self, update, context):
        query = update.callback_query
        difficulty = query.data.rsplit(":", 1)[1]
        self.storage.save_difficulty(query.from_user.id, difficulty)
        await query.answer("Настройки сохранены")
        await self.settings(update, context)

    async def ask(self, update, context):
        difficulty, *_ = self.storage.profile(update.effective_user.id)
        question = choose_question(self.questions[difficulty], context.user_data.get("previous_text"))
        options = question.options()
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(option, callback_data=f"answer:{index}")]
            for index, option in enumerate(options)
        ])
        message = await update.effective_message.reply_text(
            question.text,
            reply_markup=keyboard,
        )
        context.user_data["active"] = (message.message_id, question, options)
        context.user_data["previous_text"] = question.text

    async def finish(self, update, context, selected=None):
        _, question, _ = context.user_data["active"]
        if selected is None:
            result = "Вопрос пропущен."
        else:
            correct = selected == question.answer
            self.storage.record(update.effective_user.id, correct)
            result = "Верно!" if correct else "Неверно."
        del context.user_data["active"]
        await update.effective_message.reply_text(
            f"{result} Правильный ответ — {question.answer}.\nСледующий вопрос — /quiz"
        )

    async def button_answer(self, update, context):
        query = update.callback_query
        active = context.user_data.get("active")
        if active is None or query.message is None or query.message.message_id != active[0]:
            await query.answer("Этот вопрос уже закрыт.")
            return
        index = int(query.data.rsplit(":", 1)[1])
        await query.answer()
        await self.finish(update, context, active[2][index])

    async def text_message(self, update, context):
        message = ("Выбери ответ кнопкой под вопросом." if "active" in context.user_data
                   else "Чтобы получить вопрос, отправь /quiz.")
        await update.effective_message.reply_text(message)

    async def skip(self, update, context):
        if "active" not in context.user_data:
            await update.effective_message.reply_text("Сначала запроси вопрос командой /quiz.")
            return
        await self.finish(update, context)

    async def stats(self, update, context):
        _, correct, total = self.storage.profile(update.effective_user.id)
        percent = f"{correct / total:.0%}" if total else "0%"
        await update.effective_message.reply_text(f"Верных ответов — {correct} из {total} ({percent}).")


async def set_commands(application):
    await application.bot.set_my_commands([
        BotCommand("quiz", "Новый вопрос"),
        BotCommand("skip", "Пропустить вопрос"),
        BotCommand("settings", "Выбрать сложность"),
        BotCommand("stats", "Личный счёт"),
        BotCommand("help", "Помощь"),
    ])


async def handle_error(update, context):
    error = context.error
    logging.error("Ошибка обработки обновления (%s)", type(error).__name__)
    if isinstance(error, Conflict):
        logging.error("Для этого токена уже запущена другая копия бота.")
        context.application.stop_running()
    if isinstance(update, Update) and update.effective_message:
        try:
            if update.callback_query:
                await update.callback_query.answer()
            message = ("Не удалось открыть хранилище. Попробуй позже."
                       if isinstance(error, sqlite3.Error)
                       else "Не удалось выполнить действие. Попробуй ещё раз.")
            await update.effective_message.reply_text(message)
        except TelegramError:
            logging.warning("Не удалось отправить сообщение об ошибке.")


def build_application(token, questions, storage):
    bot = QuizBot(questions, storage)
    app = Application.builder().token(token).post_init(set_commands).build()
    app.add_handler(CommandHandler(["start", "help"], bot.help, filters.ChatType.PRIVATE))
    for command in ("quiz", "skip", "settings", "stats"):
        handler = bot.ask if command == "quiz" else getattr(bot, command)
        app.add_handler(CommandHandler(command, handler, filters.ChatType.PRIVATE))
    app.add_handler(CallbackQueryHandler(bot.save_setting, pattern=r"^set:difficulty:(easy|medium|hard)$"))
    app.add_handler(CallbackQueryHandler(bot.button_answer, pattern=r"^answer:[0-3]$"))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, bot.text_message))
    app.add_error_handler(handle_error)
    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # python-telegram-bot использует httpx внутри. В адресах запросов есть токен.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Задай переменную окружения TELEGRAM_BOT_TOKEN перед запуском.")
    try:
        questions = load_questions()
    except (OSError, csv.Error, ValueError):
        raise SystemExit("Не удалось загрузить questions.csv с GitHub. Проверь подключение и запусти бота снова.") from None
    try:
        app = build_application(token, questions, Storage())
        app.run_polling(allowed_updates=["message", "callback_query"])
    except InvalidToken:
        raise SystemExit("Telegram отклонил токен. Проверь значение TELEGRAM_BOT_TOKEN.") from None
    except NetworkError:
        raise SystemExit("Нет связи с Telegram. Проверь подключение и повтори запуск.") from None
    except sqlite3.Error:
        raise SystemExit("Не удалось открыть базу данных SQLite.") from None


if __name__ == "__main__":
    main()
