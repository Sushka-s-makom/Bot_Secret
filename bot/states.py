from aiogram.fsm.state import State, StatesGroup


class SetupStates(StatesGroup):
    waiting_phone = State()
    waiting_code = State()
    waiting_2fa = State()
    waiting_session_string = State()
    waiting_bot_token = State()
    waiting_service_chat_id = State()


class FilterStates(StatesGroup):
    waiting_add_chat = State()
    waiting_remove_chat = State()


class PrivacyStates(StatesGroup):
    waiting_confirm = State()       # для тех, кто уже на сервере — подтверждение переезда
    waiting_bot_token = State()     # сбор настроек для .env (сессия не нужна)
    waiting_service_chat_id = State()
