"""
Запусти этот скрипт ЛОКАЛЬНО на своём компьютере:

    python scripts/gen_session.py

Он возьмёт API_ID/API_HASH/PROXY_URL из .env и попросит номер телефона,
OTP и 2FA прямо в терминале.
После этого выведет строку StringSession — вставь её в бота командой /session.

Строка даёт полный доступ к аккаунту. Храни её в тайне.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from telethon.sync import TelegramClient
from telethon.sessions import StringSession
from config import API_ID, API_HASH, get_telethon_proxy


def main() -> None:
    print("=== Генератор StringSession ===\n")
    print("API_ID/API_HASH взяты из .env.")

    print("\nПодключаюсь к Telegram...")
    with TelegramClient(
        StringSession(),
        API_ID,
        API_HASH,
        proxy=get_telethon_proxy(),
    ) as client:
        client.start()  # запросит телефон, OTP и 2FA прямо здесь в терминале
        me = client.get_me()
        if getattr(me, "bot", False):
            print(
                "\nЭто сессия бота, а не пользовательского аккаунта. "
                "Для мониторинга личных чатов нужно вводить номер телефона, "
                "например +79001234567, а не token от BotFather."
            )
            return
        session_string = client.session.save()

    print("\n" + "=" * 60)
    print("Твоя StringSession (скопируй всю строку целиком):\n")
    print(session_string)
    print("=" * 60)
    print("\nВставь её в бота командой /session")


if __name__ == "__main__":
    main()
