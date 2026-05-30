import logging
from aiogram import Router
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from telethon.errors import (
    SessionPasswordNeededError,
    PhoneCodeInvalidError,
    PhoneCodeExpiredError,
    FloodWaitError,
    PhoneNumberInvalidError,
    PhoneNumberUnoccupiedError,
    PhoneNumberBannedError,
)
from bot.states import SetupStates
from core import db

router = Router()
logger = logging.getLogger(__name__)


_CODE_DELIVERY_TEXT = {
    "SentCodeTypeApp":        "в приложение Telegram",
    "SentCodeTypeSms":        "по SMS",
    "SentCodeTypeCall":       "звонком",
    "SentCodeTypeFlashCall":  "flash-звонком",
    "SentCodeTypeMissedCall": "пропущенным звонком",
    "SentCodeTypeEmailCode":  "на e-mail аккаунта",
    "SentCodeTypeFirebaseSms":"по SMS",
    "SentCodeTypeFragmentSms":"через Fragment/SMS",
}


@router.message(SetupStates.waiting_phone)
async def process_phone(message: Message, state: FSMContext, **data) -> None:
    auth_manager = data["auth_manager"]
    phone = message.text.strip().replace(" ", "")
    if not phone.startswith("+") or not phone[1:].isdigit() or len(phone) < 8:
        await message.answer(
            "⚠️ Неверный формат номера.\n"
            "Пример: <code>+79001234567</code>"
        )
        return

    await message.answer("⏳ Запрашиваю код подтверждения...")
    try:
        sent_info = await auth_manager.request_code(message.from_user.id, phone)
    except FloodWaitError as e:
        await message.answer(f"⏱ Слишком много попыток. Подожди <b>{e.seconds} сек.</b>")
        return
    except PhoneNumberInvalidError:
        await message.answer("❌ Telegram не принял этот номер. Проверь формат.")
        return
    except PhoneNumberUnoccupiedError:
        await message.answer("❌ Этот номер не зарегистрирован в Telegram.")
        return
    except PhoneNumberBannedError:
        await message.answer("❌ Этот номер заблокирован в Telegram.")
        return
    except Exception as e:
        logger.error("request_code failed for user %s: %s", message.from_user.id, e)
        await message.answer(f"❌ Ошибка: <code>{e}</code>\n\nПопробуй ещё раз:")
        return

    await state.set_state(SetupStates.waiting_code)
    delivery = _CODE_DELIVERY_TEXT.get(sent_info["type"], sent_info["type"])
    retry_hint = ""
    if sent_info.get("timeout") and sent_info.get("next_type"):
        retry_hint = f"\n\nПовторный способ будет доступен через {sent_info['timeout']} сек."

    await message.answer(
        f"📨 <b>Код отправлен {delivery}</b>\n\n"
        "Открой официальное приложение Telegram — там должно прийти "
        "сообщение от сервиса Telegram с кодом.\n"
        f"{retry_hint}\n\n"
        "Введи код сюда:"
    )


@router.message(SetupStates.waiting_code)
async def process_code(message: Message, state: FSMContext, **data) -> None:
    auth_manager = data["auth_manager"]
    userbot_manager = data["userbot_manager"]
    code = message.text.strip().replace(" ", "")
    tg_user_id = message.from_user.id

    try:
        await auth_manager.verify_code(tg_user_id, code)
    except SessionPasswordNeededError:
        await state.set_state(SetupStates.waiting_2fa)
        await message.answer(
            "🔐 <b>Требуется двухфакторная аутентификация</b>\n\n"
            "Введи облачный пароль Telegram:"
        )
        return
    except (PhoneCodeInvalidError, PhoneCodeExpiredError):
        await message.answer("❌ Неверный или устаревший код. Попробуй ещё раз:")
        return
    except Exception as e:
        logger.error("verify_code failed for user %s: %s", tg_user_id, e)
        await message.answer(f"❌ Ошибка: <code>{e}</code>")
        return

    await _after_auth(tg_user_id, message, state, auth_manager, userbot_manager)


@router.message(SetupStates.waiting_2fa)
async def process_2fa(message: Message, state: FSMContext, **data) -> None:
    auth_manager = data["auth_manager"]
    userbot_manager = data["userbot_manager"]
    tg_user_id = message.from_user.id
    try:
        await auth_manager.verify_2fa(tg_user_id, message.text.strip())
    except Exception as e:
        await message.answer(f"❌ Неверный пароль: <code>{e}</code>\n\nПопробуй ещё раз:")
        return

    await _after_auth(tg_user_id, message, state, auth_manager, userbot_manager)


async def _after_auth(tg_user_id, message, state, auth_manager, userbot_manager) -> None:
    client = auth_manager.pop_client(tg_user_id)
    replacing = userbot_manager.is_running(tg_user_id)
    started = await (
        userbot_manager.replace_user(tg_user_id, client=client)
        if replacing else
        userbot_manager.start_user(tg_user_id, client=client)
    )
    if not started:
        await message.answer("❌ Ошибка запуска мониторинга. Попробуй /start снова.")
        await state.clear()
        return

    user = await db.get_user(tg_user_id)
    if user and user.get("bot_token") and user.get("service_chat_id"):
        await state.clear()
        await message.answer(
            "✅ <b>Сессия обновлена.</b>\n\n"
            "Бот уже переключился на новый аккаунт, настройки уведомлений сохранены."
        )
        return

    await state.set_state(SetupStates.waiting_bot_token)
    await message.answer(
        "✅ <b>Авторизация прошла успешно!</b>\n\n"
        "Теперь укажи токен <b>своего бота</b> для уведомлений.\n"
        "Получить у @BotFather → /mybots → выбери бота → API Token\n\n"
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
        "тогда уведомления будут приходить тебе в личку от бота. "
        "Это удобнее всего.\n\n"
        "Как узнать свой ID: напиши боту @userinfobot — он сразу покажет твой ID.\n\n"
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
        "• Все новые сообщения кэшируются на 48 часов\n"
        "• При удалении — уведомление с содержимым придёт в твой бот\n"
        "• Исчезающие фото/видео перехватываются сразу при получении\n\n"
        "⚙️ <b>Команды:</b>\n"
        "/status — состояние системы\n"
        "/chats — настроить фильтр чатов\n"
        "/stop — остановить мониторинг"
    )
