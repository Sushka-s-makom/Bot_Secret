# Telegram Message Audit Bot

Система мониторинга удалённых сообщений в Telegram. Перехватывает удалённые сообщения и исчезающие фото/видео — и присылает уведомление с содержимым в твой бот.

## Скриншоты

![Скриншот бота](docs/screenshots/bot-preview.png)
![Самоуничтожающееся фото](docs/screenshots/disappearing-banana.png)

## Как это работает

Используется Telethon (MTProto) — это значит мониторинг идёт на уровне пользовательского аккаунта, а не бота. Только так можно читать личные чаты.

```
Входящее сообщение → сохраняется в локальный кэш (48 ч)
Удаление сообщения → уведомление с содержимым → твой бот → твой чат
Исчезающее фото   → перехватывается сразу при получении
```

## Почему это особенно полезно на iPhone

На iOS нельзя просто установить модифицированный Telegram-клиент с функциями перехвата удалённых сообщений и самоуничтожающихся медиа. Поэтому такой бот особенно полезен для пользователей iPhone: он позволяет получать уведомления о таких сообщениях без смены основного клиента и без необходимости искать сторонние форки Telegram.

## Два режима работы

### Обычный режим
Сессия хранится на сервере. Просто пишешь боту и настраиваешь через команды — без технических знаний.

### Режим полной приватности (`/full_privacy`)
Сессия **никогда не покидает твою машину**. Ты запускаешь скрипт локально — сервер участвует только при первоначальной настройке (получает токен бота и ID чата), и больше ни в чём.

---

## Быстрый старт — локальный агент (full privacy)

Этот вариант не требует доверия к серверу. Всё работает на твоей машине.

### 1. Зависимости

```bash
pip install telethon aiosqlite aiogram aiohttp-socks PySocks python-dotenv
```

### 2. Получи API_ID и API_HASH

Зайди на [my.telegram.org](https://my.telegram.org) → **App configuration** → создай приложение → скопируй `App api_id` и `App api_hash`.

### 3. Создай бота для уведомлений

Напиши [@BotFather](https://t.me/BotFather) → `/newbot` → получи токен.

### 4. Настрой .env

Скопируй шаблон:
```bash
cp .env.example .env
```

Заполни значения в `.env`:
```
API_ID=12345678
API_HASH=abcdef1234567890abcdef1234567890
BOT_TOKEN=1234567890:AABBccDDeeFFggHHiiJJkkLL
SERVICE_CHAT_ID=123456789   # твой Telegram ID — узнать у @userinfobot
```

### 5. Получи StringSession

```bash
python scripts/gen_session_standalone.py
```

Скрипт спросит номер телефона и код прямо в терминале. Никуда не отправляет — всё напрямую между твоим компьютером и Telegram.

Скопируй выведенную строку в `.env`:
```
SESSION_STRING=1BVtsOKABu...длинная строка...
```

### 6. Запусти

```bash
python scripts/local_agent.py
```

Мониторинг запущен. Сессия, медиафайлы и кэш — только на твоей машине.

### 7. Постоянная работа

**screen / tmux:**
```bash
screen -S agent
python scripts/local_agent.py
# Ctrl+A, D — отсоединиться
```

**systemd (Linux):**
```ini
[Unit]
Description=Telegram Local Agent
After=network.target

[Service]
WorkingDirectory=/path/to/bot
ExecStart=/usr/bin/python3 scripts/local_agent.py
Restart=always

[Install]
WantedBy=multi-user.target
```

---

## Self-hosting — полный стек

Если хочешь развернуть весь бот на своём сервере:

### Требования
- Python 3.11+
- VPS или любой сервер с постоянным подключением

### Установка

```bash
git clone https://github.com/Sushka-s-makom/Bot_Secret.git
cd Bot_Secret
pip install -r requirements.txt
cp .env.example .env
# Заполни .env
python main.py
```

### Переменные окружения

| Переменная | Обязательно | Описание |
|---|---|---|
| `MASTER_BOT_TOKEN` | ✅ | Токен мастер-бота (от @BotFather) |
| `API_ID` | ✅ | С my.telegram.org |
| `API_HASH` | ✅ | С my.telegram.org |
| `PROXY_URL` | — | `socks5://user:pass@host:port` |
| `TTL_HOURS` | — | Время хранения кэша (по умолчанию 48) |
| `GITHUB_REPO_URL` | — | Ссылка на репо (для команды /full_privacy) |

---

## Стек проекта

- `Python 3.11+` — основной язык проекта
- `aiogram 3` — Telegram Bot API и управление мастер-ботом
- `Telethon` — MTProto-клиент для доступа к сообщениям пользовательского аккаунта
- `SQLite + aiosqlite` — локальная база данных и асинхронная работа с ней
- `python-dotenv` — загрузка конфигурации из `.env`
- `aiohttp-socks` и `PySocks` — работа через SOCKS/HTTP proxy при необходимости
- `Telegram Bot API` — отправка уведомлений в бот
- `Telegram MTProto` — отслеживание входящих и удалённых сообщений на уровне userbot

---

## Команды бота

| Команда | Описание |
|---|---|
| `/start` | Начало настройки |
| `/session` | Вход через StringSession |
| `/status` | Текущий статус |
| `/chats` | Фильтр отслеживаемых чатов |
| `/addchat` | Добавить чат в мониторинг |
| `/removechat` | Убрать чат |
| `/clearchats` | Мониторить все чаты |
| `/stop` | Остановить мониторинг |
| `/full_privacy` | Переключиться на локальный агент |

---

## Архитектура

```
bot/                — aiogram management bot
  handlers/
    start.py        — /start
    setup.py        — FSM авторизации
    settings.py     — /status, /chats, /full_privacy и др.
  states.py         — FSM состояния
  router.py

core/
  db.py             — aiosqlite, схема БД
  storage.py        — скачивание медиа
  notifier.py       — отправка уведомлений через Bot API
  cleanup.py        — фоновая очистка TTL

userbot/
  auth.py           — авторизация (phone+OTP / StringSession)
  manager.py        — жизненный цикл Telethon клиентов
  handlers.py       — NewMessage / MessageDeleted события

scripts/local_agent.py      — автономный локальный агент (full privacy)
scripts/gen_session_standalone.py — генератор StringSession (без зависимостей проекта)
scripts/gen_session.py      — генератор для self-hosting (использует config.py)
main.py                     — точка входа для сервера
config.py                   — конфигурация из .env
```

---

## Важное о безопасности

MTProto не имеет гранулярных прав доступа — сессия Telegram даёт **полный доступ к аккаунту**. Это фундаментальное ограничение протокола, не этого проекта.

Именно поэтому рекомендуется режим `/full_privacy` — сессия остаётся на твоей машине, а не на чужом сервере. Исходный код открыт — можешь убедиться что скрипт делает только то что написано.

Отозвать доступ в любой момент: Telegram → Настройки → Конфиденциальность → Активные сеансы.
