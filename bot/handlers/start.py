import logging
from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton as Btn
from aiogram.fsm.context import FSMContext
from bot.states import SetupStates
from bot.keyboards import kb_auth_choice, kb_status_active
from core import db

router = Router()
logger = logging.getLogger(__name__)


def _active_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            Btn(text="📊 Статус", callback_data="status:open"),
            Btn(text="🔍 Фильтр чатов", callback_data="chats:open"),
        ],
        [Btn(text="🔁 Сменить сессию", callback_data="auth:change")],
        [Btn(text="⏹ Остановить мониторинг", callback_data="monitor:stop")],
        [Btn(text="🔒 Полная приватность", callback_data="auth:privacy")],
    ])


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, **data) -> None:
    userbot_manager = data["userbot_manager"]
    tg_user_id = message.from_user.id
    user = await db.get_user(tg_user_id)

    if user and userbot_manager.is_running(tg_user_id):
        await message.answer(
            "✅ <b>Мониторинг активен.</b>\n\n"
            "Выбери действие:",
            reply_markup=_active_menu_kb(),
        )
        return

    if user and (user.get("session_file") or user.get("session_string")) \
            and user.get("bot_token") and user.get("service_chat_id"):
        await message.answer("🔄 Восстанавливаю сессию...")
        success = await userbot_manager.start_user(tg_user_id)
        if success:
            await message.answer(
                "✅ <b>Мониторинг возобновлён.</b>",
                reply_markup=kb_status_active(),
            )
            return
        await message.answer(
            "⚠️ <b>Сессия устарела</b> — нужна повторная авторизация.\n\n"
            "Выбери способ входа:",
            reply_markup=kb_auth_choice(),
        )
        await db.upsert_user(tg_user_id)
        return

    await db.upsert_user(tg_user_id)
    await message.answer(
        "👋 Привет!\n\n"
        "Бот следит за чатами и присылает уведомление, "
        "если кто-то <b>удалил сообщение</b> или прислал <b>исчезающее фото/видео</b>.\n\n"
        "<b>Обычный режим</b> — входишь по номеру, сессия на сервере.\n"
        "<b>Приватный режим</b> — скрипт у тебя локально, сессия никуда не уходит.\n\n"
        "Выбери как хочешь войти:",
        reply_markup=kb_auth_choice(),
    )
