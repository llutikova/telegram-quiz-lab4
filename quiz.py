import csv
import io
import random
from dataclasses import dataclass
from urllib.request import Request, urlopen


DIFFICULTIES = {"easy": "Лёгкая", "medium": "Средняя", "hard": "Сложная"}
API_URL = "https://api.github.com/repos/llutikova/telegram-quiz-lab4/contents/questions.csv"
CSV_FIELDS = ("difficulty", "question", "answer", "wrong_1", "wrong_2", "wrong_3")


@dataclass(frozen=True)
class Question:
    text: str
    answer: str
    wrong: tuple[str, str, str]

    def options(self):
        options = [self.answer, *self.wrong]
        random.shuffle(options)
        return options


def read_questions(file):
    reader = csv.DictReader(file, strict=True)
    if not set(CSV_FIELDS).issubset(reader.fieldnames or ()):
        raise ValueError("В CSV отсутствуют поля вопроса.")

    questions = {difficulty: [] for difficulty in DIFFICULTIES}
    for row in reader:
        difficulty, text, answer, first, second, third = (
            (row[field] or "").strip() for field in CSV_FIELDS
        )
        options = {value.casefold() for value in (answer, first, second, third)}
        if difficulty not in questions or not text or "" in options or len(options) != 4:
            raise ValueError(f"Некорректный вопрос в строке {reader.line_num}.")
        questions[difficulty].append(Question(text, answer, (first, second, third)))
    if not all(questions.values()):
        raise ValueError("В CSV должны быть вопросы каждого уровня сложности.")
    return questions


def load_questions():
    request = Request(API_URL, headers={
        "Accept": "application/vnd.github.raw+json",
        "User-Agent": "telegram-quiz-lab4",
    })
    with urlopen(request, timeout=4) as response:
        content = response.read().decode("utf-8-sig")
    return read_questions(io.StringIO(content, newline=""))


def choose_question(questions, previous_text):
    available = [question for question in questions if question.text != previous_text]
    return random.choice(available or questions)
