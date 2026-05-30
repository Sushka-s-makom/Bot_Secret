from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton as Btn


def kb_auth_choice() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="📱 Войти по номеру телефона", callback_data="auth:phone")],
        [Btn(text="🔑 Войти через StringSession", callback_data="auth:session")],
        [Btn(text="🔒 Полная приватность", callback_data="auth:privacy")],
    ])


def kb_status_active() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            Btn(text="🔍 Фильтр чатов", callback_data="chats:open"),
            Btn(text="⏹ Остановить", callback_data="monitor:stop"),
        ],
        [Btn(text="🔁 Сменить сессию", callback_data="auth:change")],
    ])


def kb_status_stopped() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="▶️ Возобновить мониторинг", callback_data="monitor:resume")],
        [
            Btn(text="🔍 Фильтр чатов", callback_data="chats:open"),
            Btn(text="🔒 Приватность", callback_data="auth:privacy"),
        ],
    ])


def kb_setup_done() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            Btn(text="🔍 Фильтр чатов", callback_data="chats:open"),
            Btn(text="📊 Статус", callback_data="status:open"),
        ],
    ])


def kb_chats(has_chats: bool) -> InlineKeyboardMarkup:
    rows = [[Btn(text="➕ Добавить чат", callback_data="chats:add")]]
    if has_chats:
        rows.append([
            Btn(text="➖ Удалить чат", callback_data="chats:remove"),
            Btn(text="🗑 Сбросить всё", callback_data="chats:clear"),
        ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def kb_privacy_confirm() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            Btn(text="✅ Да, переключить", callback_data="privacy:confirm"),
            Btn(text="❌ Отмена", callback_data="privacy:cancel"),
        ],
    ])


def kb_back_to_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [Btn(text="◀️ Главное меню", callback_data="menu:main")],
    ])
