# Telegram-квиз

Лабораторная работа № 4, вариант 16. Бот задаёт случайные вопросы, проверяет ответы и показывает личный счёт.

## Запуск из PowerShell

Нужны Python 3.10+ и токен бота от [@BotFather](https://t.me/BotFather). Чтобы создать своего бота, отправь команду /newbot в личном чате с BotFather. Открой PowerShell в папке проекта.

~~~powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$secret = Read-Host "Токен Telegram-бота" -AsSecureString
$env:TELEGRAM_BOT_TOKEN = [System.Net.NetworkCredential]::new('', $secret).Password
try { .\.venv\Scripts\python.exe bot.py }
finally { Remove-Item Env:TELEGRAM_BOT_TOKEN -ErrorAction SilentlyContinue }
~~~

Для остановки нажми Ctrl+C. Одновременно запускай одну копию бота с этим токеном.

## Как играть

| Команда | Действие |
| --- | --- |
| /start, /help | Показать команды |
| /quiz | Задать новый вопрос |
| /settings | Выбрать один из трёх уровней сложности |
| /skip | Показать ответ и пропустить вопрос без изменения счёта |
| /stats | Показать число верных ответов и число попыток |

Под каждым русскоязычным вопросом четыре кнопки. При запуске бот загружает [questions.csv](questions.csv) через [GitHub REST API](https://docs.github.com/en/rest/repos/contents#get-repository-content). Если GitHub недоступен, бот выводит ошибку в терминал.

Сложность и счёт хранятся в SQLite. Активный вопрос хранится в памяти. После перезапуска можно запросить новый. Игра идёт в личном чате с ботом.

## Проверки

Команда .\.venv\Scripts\python.exe -m unittest -v запускает тесты. Они проверяют загрузку CSV, обработку сбоя сети, ответы кнопками и сохранение счёта.
