from pathlib import Path
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message, BufferedInputFile
from aiogram.fsm.context import FSMContext
from bot.states import SetupStates, FilterStates, PrivacyStates
from bot.keyboards import (
    kb_status_active,
    kb_status_stopped,
    kb_chats,
    kb_back_to_menu,
    kb_privacy_confirm,
    kb_setup_done,
)
from bot.texts import full_privacy_text
from config import GITHUB_REPO_URL
from core import db

router = Router()


@router.message(Command("status"))
async def cmd_status(message: Message, **data) -> None:
    userbot_manager = data["userbot_manager"]
    user = await db.get_user(message.from_user.id)
    if not user:
        await message.answer(
            "⚠️ Мониторинг ещё не настроен.\n"
            "Используй /start чтобы начать."
        )
        return

    running = userbot_manager.is_running(message.from_user.id)
    auth_method = "StringSession" if user.get("session_string") else "Телефон + код"
    icon = "🟢" if running else "🔴"
    status_text = "активен" if running else "остановлен"

    chats = await db.get_allowed_chats(message.from_user.id)
    filter_text = f"{len(chats)} чат(ов)" if chats else "все чаты"

    kb = kb_status_active() if running else kb_status_stopped()
    await message.answer(
        f"📊 <b>Статус мониторинга</b>\n\n"
        f"{icon} <b>Мониторинг:</b> {status_text}\n"
        f"📱 <b>Телефон:</b> <code>{user.get('phone') or 'не задан'}</code>\n"
        f"🔑 <b>Авторизация:</b> {auth_method}\n"
        f"🤖 <b>Бот уведомлений:</b> {'настроен ✅' if user.get('bot_token') else '⚠️ не настроен'}\n"
        f"💬 <b>Чат уведомлений:</b> <code>{user.get('service_chat_id') or 'не задан'}</code>\n"
        f"🔍 <b>Фильтр чатов:</b> {filter_text}",
        reply_markup=kb,
    )


@router.message(Command("stop"))
async def cmd_stop(message: Message, **data) -> None:
    userbot_manager = data["userbot_manager"]
    if not userbot_manager.is_running(message.from_user.id):
        await message.answer(
            "⚠️ Мониторинг и так не запущен.",
            reply_markup=kb_status_stopped(),
        )
        return
    await userbot_manager.stop_user(message.from_user.id)
    await message.answer(
        "⏹ <b>Мониторинг остановлен.</b>\n\n"
        "Твои данные сохранены — можно возобновить в любой момент.",
        reply_markup=kb_status_stopped(),
    )


@router.message(Command("session"))
async def cmd_session(message: Message, state: FSMContext, **data) -> None:
    await db.upsert_user(message.from_user.id)
    await state.set_state(SetupStates.waiting_session_string)
    await message.answer(
        "🔑 <b>Вход через StringSession</b>\n\n"
        "Если мониторинг уже работает, после успешной проверки старая сессия "
        "будет автоматически заменена новой.\n\n"
        "Этот способ безопаснее: код вводишь в терминале на <b>своём компьютере</b>, "
        "а не в боте.\n\n"
        "Запусти скрипт локально:\n"
        "<code>python scripts/gen_session.py</code>\n\n"
        "Он попросит номер и код прямо в терминале, "
        "затем выведет длинную строку — вставь её сюда:"
    )


@router.message(Command("chats"))
async def cmd_chats(message: Message) -> None:
    chats = await db.get_allowed_chats(message.from_user.id)
    if chats:
        chat_list = "\n".join(f"  • <code>{c}</code>" for c in chats)
        text = (
            f"🔍 <b>Фильтр чатов</b>\n\n"
            f"Мониторятся только {len(chats)} чат(ов):\n{chat_list}\n\n"
            "Добавь или удали чат кнопками ниже."
        )
    else:
        text = (
            "🔍 <b>Фильтр чатов</b>\n\n"
            "Фильтр не задан — мониторятся <b>все</b> чаты.\n\n"
            "Добавь конкретный чат, чтобы ограничить мониторинг только им."
        )
    await message.answer(text, reply_markup=kb_chats(bool(chats)))


@router.message(Command("addchat"))
async def cmd_addchat(message: Message, state: FSMContext) -> None:
    await state.set_state(FilterStates.waiting_add_chat)
    await message.answer(
        "➕ <b>Добавление чата</b>\n\n"
        "Введи числовой ID чата:\n\n"
        "💡 Как узнать ID:\n"
        "→ Перешли любое сообщение из нужного чата боту @userinfobot\n"
        "→ Личка: положительное число (ID собеседника)\n"
        "→ Группа/канал: отрицательное, например <code>-1001234567890</code>"
    )


@router.message(FilterStates.waiting_add_chat)
async def process_add_chat(message: Message, state: FSMContext) -> None:
    try:
        chat_id = int(message.text.strip())
    except ValueError:
        await message.answer("⚠️ Ожидается числовой ID. Попробуй ещё раз:")
        return
    await db.add_allowed_chat(message.from_user.id, chat_id)
    await state.clear()
    chats = await db.get_allowed_chats(message.from_user.id)
    chat_list = "\n".join(f"  • <code>{c}</code>" for c in chats)
    await message.answer(
        f"✅ Чат <code>{chat_id}</code> добавлен.\n\n"
        f"Список ({len(chats)}):\n{chat_list}",
        reply_markup=kb_chats(True),
    )


@router.message(Command("removechat"))
async def cmd_removechat(message: Message, state: FSMContext) -> None:
    chats = await db.get_allowed_chats(message.from_user.id)
    if not chats:
        await message.answer(
            "⚠️ Список пуст — сейчас мониторятся все чаты.",
            reply_markup=kb_chats(False),
        )
        return
    chat_list = "\n".join(f"  • <code>{c}</code>" for c in chats)
    await state.set_state(FilterStates.waiting_remove_chat)
    await message.answer(
        f"➖ <b>Удаление чата</b>\n\n"
        f"Текущий список:\n{chat_list}\n\n"
        "Введи ID чата для удаления:"
    )


@router.message(FilterStates.waiting_remove_chat)
async def process_remove_chat(message: Message, state: FSMContext) -> None:
    try:
        chat_id = int(message.text.strip())
    except ValueError:
        await message.answer("⚠️ Ожидается числовой ID. Попробуй ещё раз:")
        return
    await db.remove_allowed_chat(message.from_user.id, chat_id)
    await state.clear()
    chats = await db.get_allowed_chats(message.from_user.id)
    if chats:
        chat_list = "\n".join(f"  • <code>{c}</code>" for c in chats)
        await message.answer(
            f"✅ Удалено. Остаток ({len(chats)}):\n{chat_list}",
            reply_markup=kb_chats(True),
        )
    else:
        await message.answer(
            "✅ Удалено. Список пуст — мониторятся все чаты.",
            reply_markup=kb_chats(False),
        )


@router.message(Command("clearchats"))
async def cmd_clearchats(message: Message) -> None:
    await db.clear_allowed_chats(message.from_user.id)
    await message.answer(
        "✅ Фильтр сброшен — мониторятся все чаты.",
        reply_markup=kb_chats(False),
    )


@router.message(Command("full_privacy"))
async def cmd_full_privacy(message: Message, state: FSMContext, **data) -> None:
    userbot_manager = data["userbot_manager"]
    already_on_server = userbot_manager.is_running(message.from_user.id)

    repo_line = (
        f"\n\n📖 <a href='{GITHUB_REPO_URL}'>Исходный код на GitHub</a>"
        if GITHUB_REPO_URL else ""
    )

    text = full_privacy_text(already_on_server) + repo_line

    if already_on_server:
        await state.set_state(PrivacyStates.waiting_confirm)
        await message.answer(
            text,
            reply_markup=kb_privacy_confirm(),
            disable_web_page_preview=True,
        )
    else:
        await state.set_state(PrivacyStates.waiting_bot_token)
        await message.answer(text, disable_web_page_preview=True)
        await message.answer(
            "Введи токен <b>своего бота</b> для уведомлений\n"
            "(получить у @BotFather → /mybots → API Token):\n\n"
            "Пример: <code>1234567890:AABBccDDeeFFggHHiiJJkkLL</code>"
        )


@router.message(PrivacyStates.waiting_confirm)
async def process_privacy_confirm(message: Message, state: FSMContext, **data) -> None:
    await state.clear()
    if message.text.strip().upper() != "ДА":
        await message.answer(
            "Отменено. Мониторинг продолжает работать на сервере.",
            reply_markup=kb_status_active(),
        )
        return

    userbot_manager = data["userbot_manager"]
    tg_user_id = message.from_user.id
    user = await db.get_user(tg_user_id)

    await userbot_manager.stop_user(tg_user_id)
    await db.update_user(tg_user_id, session_string=None, session_file=None, is_active=0)

    bot_token = user.get("bot_token", "") if user else ""
    service_chat_id = user.get("service_chat_id", "") if user else ""
    await _send_privacy_files(message, bot_token, service_chat_id, deleted_from_server=True)


@router.message(PrivacyStates.waiting_bot_token)
async def process_privacy_bot_token(message: Message, state: FSMContext) -> None:
    token = message.text.strip()
    parts = token.split(":")
    if len(parts) != 2 or not parts[0].isdigit() or len(parts[1]) < 30:
        await message.answer(
            "⚠️ Токен выглядит неверно. Формат:\n"
            "<code>1234567890:AABBccDDeeFFggHHiiJJkkLL</code>\n\nПопробуй ещё раз:"
        )
        return
    await state.update_data(bot_token=token)
    await state.set_state(PrivacyStates.waiting_service_chat_id)
    await message.answer(
        "Введи <b>ID чата</b> для уведомлений.\n\n"
        "💡 Проще всего использовать свой Telegram ID — "
        "напиши @userinfobot и он покажет твой ID.\n\n"
        "Пример: <code>123456789</code>"
    )


@router.message(PrivacyStates.waiting_service_chat_id)
async def process_privacy_chat_id(message: Message, state: FSMContext) -> None:
    try:
        chat_id = int(message.text.strip())
    except ValueError:
        await message.answer("⚠️ Ожидается числовой ID. Попробуй ещё раз:")
        return

    data = await state.get_data()
    bot_token = data["bot_token"]
    await state.clear()
    await _send_privacy_files(message, bot_token, chat_id, deleted_from_server=False)


async def _send_privacy_files(
    message: Message,
    bot_token: str,
    service_chat_id,
    deleted_from_server: bool,
) -> None:
    root = Path(__file__).parent.parent.parent
    scripts_dir = root / "scripts"

    agent_file = BufferedInputFile(
        (scripts_dir / "local_agent.py").read_bytes(),
        filename="local_agent.py",
    )
    gen_file = BufferedInputFile(
        (scripts_dir / "gen_session_standalone.py").read_bytes(),
        filename="gen_session_standalone.py",
    )

    env_content = (
        "# Получить на https://my.telegram.org → App configuration\n"
        "API_ID=\n"
        "API_HASH=\n"
        "\n"
        "# Запусти scripts/gen_session_standalone.py — он выведет эту строку\n"
        "SESSION_STRING=\n"
        "\n"
        "# Уже заполнено:\n"
        f"BOT_TOKEN={bot_token}\n"
        f"SERVICE_CHAT_ID={service_chat_id}\n"
        "\n"
        "# Раскомментируй если нужен прокси:\n"
        "# PROXY_URL=socks5://user:pass@host:port\n"
        "\n"
        "# Через запятую — только эти чаты. Пусто = все:\n"
        "# ALLOWED_CHAT_IDS=123456,-1001234567890\n"
        "\n"
        "TTL_HOURS=48\n"
    )
    env_file = BufferedInputFile(env_content.encode(), filename=".env")

    prefix = "✅ <b>Сессия удалена с сервера.</b>\n\n" if deleted_from_server else ""

    await message.answer(
        f"{prefix}"
        "📦 <b>Три файла для запуска — пришлю сейчас.</b>\n\n"
        "<b>Порядок действий:</b>\n"
        "① Открой <code>.env</code> — заполни API_ID и API_HASH "
        "(получить на <a href='https://my.telegram.org'>my.telegram.org</a> → App configuration)\n"
        "② Запусти <code>python scripts/gen_session_standalone.py</code> — получишь SESSION_STRING\n"
        "③ Вставь SESSION_STRING в <code>.env</code>\n"
        "④ Запусти <code>python scripts/local_agent.py</code> — мониторинг работает локально\n\n"
        "<b>Установка зависимостей:</b>\n"
        "<code>pip install telethon aiosqlite aiogram aiohttp-socks PySocks python-dotenv</code>",
        disable_web_page_preview=True,
    )
    await message.answer_document(
        env_file,
        caption="① Файл .env — BOT_TOKEN и SERVICE_CHAT_ID уже заполнены. Добавь API_ID, API_HASH и SESSION_STRING.",
    )
    await message.answer_document(
        gen_file,
        caption="② Запусти один раз в терминале — получишь SESSION_STRING для .env",
    )
    await message.answer_document(
        agent_file,
        caption="③ Основной скрипт — держи запущенным постоянно",
    )


@router.message(SetupStates.waiting_session_string)
async def process_session_string(message: Message, state: FSMContext, **data) -> None:
    auth_manager = data["auth_manager"]
    userbot_manager = data["userbot_manager"]
    tg_user_id = message.from_user.id
    session_string = message.text.strip()

    if len(session_string) < 50:
        await message.answer("Строка слишком короткая. Убедись, что скопировал полностью.")
        return

    await message.answer("⏳ Проверяю сессию...")
    try:
        await auth_manager.auth_via_string_session(tg_user_id, session_string)
    except Exception as e:
        await message.answer(
            f"❌ Не удалось подключиться: <code>{e}</code>\n\n"
            "Попробуй сгенерировать новую строку через <code>python scripts/gen_session.py</code>"
        )
        return

    replacing = userbot_manager.is_running(tg_user_id)
    started = await (
        userbot_manager.replace_user(tg_user_id)
        if replacing else
        userbot_manager.start_user(tg_user_id)
    )
    if not started:
        await message.answer(
            "⚠️ Сессия принята, но мониторинг не запустился.\n"
            "Попробуй /start."
        )
        await state.clear()
        return

    user = await db.get_user(tg_user_id)
    if user and user.get("bot_token") and user.get("service_chat_id"):
        await state.clear()
        await message.answer(
            "✅ <b>Сессия обновлена.</b>\n\n"
            "Бот уже переключился на новый аккаунт, настройки уведомлений сохранены.",
            reply_markup=kb_setup_done(),
        )
        return

    await state.set_state(SetupStates.waiting_bot_token)
    await message.answer(
        "✅ <b>Сессия подключена! Мониторинг запущен.</b>\n\n"
        "Теперь укажи токен <b>своего бота</b> для уведомлений.\n"
        "Получить у @BotFather → /mybots → API Token\n\n"
        "Пример:\n<code>1234567890:AABBccDDeeFFggHHiiJJkkLL</code>"
    )


@router.message(SetupStates.waiting_bot_token)
async def process_bot_token(message: Message, state: FSMContext) -> None:
    token = message.text.strip()
    parts = token.split(":")
    if len(parts) != 2 or not parts[0].isdigit() or len(parts[1]) < 30:
        await message.answer(
            "⚠️ Токен выглядит неверно. Формат:\n"
            "<code>1234567890:AABBccDDeeFFggHHiiJJkkLL</code>\n\n"
            "Попробуй ещё раз:"
        )
        return

    await db.update_user(message.from_user.id, bot_token=token)
    await state.set_state(SetupStates.waiting_service_chat_id)
    await message.answer(
        "✅ Токен принят!\n\n"
        "Теперь укажи <b>ID чата</b>, куда будут приходить уведомления.\n\n"
        "💡 <b>Рекомендуем:</b> используй свой личный Telegram ID — "
        "тогда уведомления будут приходить тебе в личку от бота.\n\n"
        "Как узнать свой ID: напиши боту @userinfobot — он сразу покажет.\n\n"
        "Для группы или канала: перешли любое сообщение оттуда тому же @userinfobot.\n\n"
        "Пример: <code>123456789</code>"
    )


@router.message(SetupStates.waiting_service_chat_id)
async def process_service_chat_id(message: Message, state: FSMContext) -> None:
    try:
        chat_id = int(message.text.strip())
    except ValueError:
        await message.answer(
            "⚠️ Ожидается числовой ID.\n"
            "Пример: <code>-1001234567890</code>"
        )
        return

    await db.update_user(message.from_user.id, service_chat_id=chat_id, is_active=1)
    await state.clear()
    await message.answer(
        "🎉 <b>Всё готово! Мониторинг запущен.</b>\n\n"
        "📋 <b>Что происходит:</b>\n"
        "• Новые сообщения кэшируются на 48 часов\n"
        "• При удалении — уведомление с содержимым придёт в твой бот\n"
        "• Исчезающие фото/видео перехватываются сразу при получении\n\n"
        "Управление через кнопки:",
        reply_markup=kb_setup_done(),
    )
