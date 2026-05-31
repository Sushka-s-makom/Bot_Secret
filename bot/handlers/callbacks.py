import logging
from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
from bot.states import SetupStates, FilterStates, PrivacyStates
from bot.keyboards import (
    kb_auth_choice,
    kb_status_active,
    kb_status_stopped,
    kb_chats,
    kb_back_to_menu,
    kb_privacy_confirm,
)
from bot.texts import full_privacy_text
from config import GITHUB_REPO_URL
from core import db

router = Router()
logger = logging.getLogger(__name__)


def _main_menu_text(running: bool) -> str:
    icon = "🟢" if running else "🔴"
    status = "активен" if running else "остановлен"
    return (
        f"🏠 <b>Главное меню</b>\n\n"
        f"{icon} Мониторинг: <b>{status}</b>\n\n"
        "Выбери действие:"
    )


async def _main_menu_kb(tg_user_id: int, userbot_manager):
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton as Btn
    running = userbot_manager.is_running(tg_user_id)
    rows = [
        [Btn(text="📊 Статус", callback_data="status:open")],
        [Btn(text="🔍 Фильтр чатов", callback_data="chats:open")],
    ]
    if running:
        rows.append([Btn(text="🔁 Сменить сессию", callback_data="auth:change")])
        rows.append([Btn(text="⏹ Остановить мониторинг", callback_data="monitor:stop")])
    else:
        rows.append([Btn(text="▶️ Возобновить мониторинг", callback_data="monitor:resume")])
    rows.append([Btn(text="🔒 Полная приватность", callback_data="auth:privacy")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "menu:main")
async def cb_main_menu(call: CallbackQuery, **data) -> None:
    userbot_manager = data["userbot_manager"]
    running = userbot_manager.is_running(call.from_user.id)
    kb = await _main_menu_kb(call.from_user.id, userbot_manager)
    await call.message.edit_text(_main_menu_text(running), reply_markup=kb)
    await call.answer()


@router.callback_query(F.data == "auth:change")
async def cb_auth_change(call: CallbackQuery) -> None:
    await call.message.edit_text(
        "🔁 <b>Смена сессии</b>\n\n"
        "Можно войти в другой Telegram-аккаунт без предварительной остановки.\n"
        "Старая сессия продолжит работать, пока новая не подтвердится, "
        "после чего бот автоматически переключится на неё.\n\n"
        "Выбери способ входа:",
        reply_markup=kb_auth_choice(),
    )
    await call.answer()


@router.callback_query(F.data == "auth:phone")
async def cb_auth_phone(call: CallbackQuery, state: FSMContext, **data) -> None:
    await db.upsert_user(call.from_user.id)
    await state.set_state(SetupStates.waiting_phone)
    await call.message.edit_text(
        "📱 <b>Вход по номеру телефона</b>\n\n"
        "Если мониторинг уже работает, после успешного входа текущая сессия "
        "будет автоматически заменена новой.\n\n"
        "Введи номер в международном формате:\n"
        "<code>+79001234567</code>\n\n"
        "Telegram пришлёт код подтверждения в приложение или по SMS."
    )
    await call.answer()


@router.callback_query(F.data == "auth:session")
async def cb_auth_session(call: CallbackQuery, state: FSMContext, **data) -> None:
    await db.upsert_user(call.from_user.id)
    await state.set_state(SetupStates.waiting_session_string)
    await call.message.edit_text(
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
    await call.answer()


@router.callback_query(F.data == "auth:privacy")
async def cb_auth_privacy(call: CallbackQuery, state: FSMContext, **data) -> None:
    userbot_manager = data["userbot_manager"]
    already_on_server = userbot_manager.is_running(call.from_user.id)

    repo_line = (
        f"\n\n📖 <a href='{GITHUB_REPO_URL}'>Исходный код на GitHub</a>"
        if GITHUB_REPO_URL else ""
    )

    if already_on_server:
        await state.set_state(PrivacyStates.waiting_confirm)
        await call.message.edit_text(
            full_privacy_text(already_on_server=True) + repo_line,
            reply_markup=kb_privacy_confirm(),
            disable_web_page_preview=True,
        )
    else:
        await state.set_state(PrivacyStates.waiting_bot_token)
        await call.message.edit_text(
            full_privacy_text(already_on_server=False) + repo_line,
            disable_web_page_preview=True,
        )
        await call.message.answer(
            "Введи токен <b>своего бота</b> для уведомлений\n"
            "(получить у @BotFather → /mybots → API Token):\n\n"
            "Пример: <code>1234567890:AABBccDDeeFFggHHiiJJkkLL</code>"
        )
    await call.answer()


@router.callback_query(F.data == "privacy:confirm")
async def cb_privacy_confirm(call: CallbackQuery, state: FSMContext, **data) -> None:
    userbot_manager = data["userbot_manager"]
    tg_user_id = call.from_user.id
    user = await db.get_user(tg_user_id)

    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("Удаляю сессию с сервера...")

    await userbot_manager.stop_user(tg_user_id)
    await db.update_user(tg_user_id, session_string=None, session_file=None, is_active=0)

    bot_token = user.get("bot_token", "") if user else ""
    service_chat_id = user.get("service_chat_id", "") if user else ""

    from bot.handlers.settings import _send_privacy_files
    await _send_privacy_files(call.message, bot_token, service_chat_id, deleted_from_server=True)


@router.callback_query(F.data == "privacy:cancel")
async def cb_privacy_cancel(call: CallbackQuery, state: FSMContext, **data) -> None:
    await state.clear()
    userbot_manager = data["userbot_manager"]
    running = userbot_manager.is_running(call.from_user.id)
    kb = await _main_menu_kb(call.from_user.id, userbot_manager)
    await call.message.edit_text(
        "Отменено. Мониторинг продолжает работать на сервере.\n\n"
        + _main_menu_text(running),
        reply_markup=kb,
    )
    await call.answer()


@router.callback_query(F.data == "status:open")
async def cb_status(call: CallbackQuery, **data) -> None:
    userbot_manager = data["userbot_manager"]
    user = await db.get_user(call.from_user.id)
    if not user:
        await call.answer("Мониторинг ещё не настроен", show_alert=True)
        return

    running = userbot_manager.is_running(call.from_user.id)
    auth_method = "StringSession" if user.get("session_string") else "Телефон + код"
    icon = "🟢" if running else "🔴"
    status_text = "активен" if running else "остановлен"

    chats = await db.get_allowed_chats(call.from_user.id)
    filter_text = f"{len(chats)} чат(ов)" if chats else "все чаты"

    kb = kb_status_active() if running else kb_status_stopped()
    await call.message.edit_text(
        f"📊 <b>Статус мониторинга</b>\n\n"
        f"{icon} <b>Мониторинг:</b> {status_text}\n"
        f"📱 <b>Телефон:</b> <code>{user.get('phone') or 'не задан'}</code>\n"
        f"🔑 <b>Авторизация:</b> {auth_method}\n"
        f"🤖 <b>Бот уведомлений:</b> {'настроен ✅' if user.get('bot_token') else '⚠️ не настроен'}\n"
        f"💬 <b>Чат уведомлений:</b> <code>{user.get('service_chat_id') or 'не задан'}</code>\n"
        f"🔍 <b>Фильтр чатов:</b> {filter_text}",
        reply_markup=kb,
    )
    await call.answer()


@router.callback_query(F.data == "monitor:stop")
async def cb_monitor_stop(call: CallbackQuery, **data) -> None:
    userbot_manager = data["userbot_manager"]
    if not userbot_manager.is_running(call.from_user.id):
        await call.answer("Мониторинг и так не запущен", show_alert=True)
        return
    await userbot_manager.stop_user(call.from_user.id)
    await call.message.edit_text(
        "⏹ <b>Мониторинг остановлен.</b>\n\n"
        "Твои данные сохранены — можно возобновить в любой момент.",
        reply_markup=kb_status_stopped(),
    )
    await call.answer("Остановлено")


@router.callback_query(F.data == "monitor:resume")
async def cb_monitor_resume(call: CallbackQuery, **data) -> None:
    userbot_manager = data["userbot_manager"]
    if userbot_manager.is_running(call.from_user.id):
        await call.answer("Уже запущен", show_alert=True)
        return
    await call.answer("Запускаю...")
    success = await userbot_manager.start_user(call.from_user.id)
    if success:
        await call.message.edit_text(
            "✅ <b>Мониторинг возобновлён.</b>",
            reply_markup=kb_status_active(),
        )
    else:
        await call.message.edit_text(
            "❌ Не удалось запустить мониторинг.\n"
            "Возможно, сессия устарела — попробуй авторизоваться заново через /start.",
            reply_markup=kb_back_to_menu(),
        )


@router.callback_query(F.data == "chats:open")
async def cb_chats_open(call: CallbackQuery, **data) -> None:
    chats = await db.get_allowed_chats(call.from_user.id)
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
    await call.message.edit_text(text, reply_markup=kb_chats(bool(chats)))
    await call.answer()


@router.callback_query(F.data == "chats:add")
async def cb_chats_add(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(FilterStates.waiting_add_chat)
    await call.message.edit_text(
        "➕ <b>Добавление чата</b>\n\n"
        "Введи числовой ID чата:\n\n"
        "💡 Как узнать ID:\n"
        "→ Перешли любое сообщение из нужного чата боту @userinfobot\n"
        "→ Личка: положительное число (ID собеседника)\n"
        "→ Группа/канал: отрицательное, например <code>-1001234567890</code>"
    )
    await call.answer()


@router.callback_query(F.data == "chats:remove")
async def cb_chats_remove(call: CallbackQuery, state: FSMContext) -> None:
    chats = await db.get_allowed_chats(call.from_user.id)
    if not chats:
        await call.answer("Список пуст", show_alert=True)
        return
    chat_list = "\n".join(f"  • <code>{c}</code>" for c in chats)
    await state.set_state(FilterStates.waiting_remove_chat)
    await call.message.edit_text(
        f"➖ <b>Удаление чата</b>\n\n"
        f"Текущий список:\n{chat_list}\n\n"
        "Введи ID чата для удаления:"
    )
    await call.answer()


@router.callback_query(F.data == "chats:clear")
async def cb_chats_clear(call: CallbackQuery) -> None:
    await db.clear_allowed_chats(call.from_user.id)
    await call.message.edit_text(
        "✅ <b>Фильтр сброшен.</b>\n\n"
        "Теперь мониторятся все чаты.",
        reply_markup=kb_chats(False),
    )
    await call.answer("Сброшено")
