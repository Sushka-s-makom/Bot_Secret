import aiosqlite
from datetime import datetime, timedelta, timezone
from config import DB_PATH, TTL_HOURS

_CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
    tg_user_id      INTEGER PRIMARY KEY,
    phone           TEXT,
    session_file    TEXT,
    session_string  TEXT,
    bot_token       TEXT,
    service_chat_id INTEGER,
    is_active       INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL
)
"""

_CREATE_MESSAGES = """
CREATE TABLE IF NOT EXISTS messages (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_user_id     INTEGER NOT NULL REFERENCES users(tg_user_id),
    chat_id           INTEGER NOT NULL,
    message_id        INTEGER NOT NULL,
    sender_id         INTEGER,
    sender_username   TEXT,
    sender_first_name TEXT,
    sender_last_name  TEXT,
    chat_title        TEXT,
    text              TEXT,
    content_type      TEXT NOT NULL DEFAULT 'text',
    is_view_once      INTEGER NOT NULL DEFAULT 0,
    file_path         TEXT,
    sent_at           TEXT NOT NULL,
    saved_at          TEXT NOT NULL,
    expires_at        TEXT NOT NULL,
    UNIQUE(owner_user_id, chat_id, message_id)
)
"""

_CREATE_ALLOWED_CHATS = """
CREATE TABLE IF NOT EXISTS allowed_chats (
    owner_user_id INTEGER NOT NULL REFERENCES users(tg_user_id),
    chat_id       INTEGER NOT NULL,
    PRIMARY KEY (owner_user_id, chat_id)
)
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(_CREATE_USERS)
        await db.execute(_CREATE_MESSAGES)
        await db.execute(_CREATE_ALLOWED_CHATS)
        await _migrate(db)
        await db.commit()


async def _migrate(db: aiosqlite.Connection) -> None:
    async with db.execute("PRAGMA table_info(users)") as cursor:
        user_cols = {row[1] for row in await cursor.fetchall()}
    if "session_string" not in user_cols:
        await db.execute("ALTER TABLE users ADD COLUMN session_string TEXT")

    async with db.execute("PRAGMA table_info(messages)") as cursor:
        msg_cols = {row[1] for row in await cursor.fetchall()}
    if "chat_title" not in msg_cols:
        await db.execute("ALTER TABLE messages ADD COLUMN chat_title TEXT")


async def upsert_user(tg_user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT OR IGNORE INTO users (tg_user_id, created_at)
               VALUES (?, ?)""",
            (tg_user_id, _now().isoformat()),
        )
        await db.commit()


async def update_user(tg_user_id: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [tg_user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {cols} WHERE tg_user_id = ?", values)
        await db.commit()


async def get_user(tg_user_id: int) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE tg_user_id = ?", (tg_user_id,)
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_all_active_users() -> list[dict]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM users WHERE is_active = 1"
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]


async def save_message(
    *,
    owner_user_id: int,
    chat_id: int,
    chat_title: str | None,
    message_id: int,
    sender_id: int | None,
    sender_username: str | None,
    sender_first_name: str | None,
    sender_last_name: str | None,
    text: str,
    content_type: str,
    is_view_once: bool,
    file_path: str | None,
    sent_at: datetime,
) -> None:
    now = _now()
    expires_at = now + timedelta(hours=TTL_HOURS)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT OR REPLACE INTO messages
               (owner_user_id, chat_id, chat_title, message_id, sender_id, sender_username,
                sender_first_name, sender_last_name, text, content_type, is_view_once,
                file_path, sent_at, saved_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                owner_user_id, chat_id, chat_title, message_id, sender_id, sender_username,
                sender_first_name, sender_last_name, text, content_type,
                int(is_view_once), file_path,
                sent_at.isoformat(), now.isoformat(), expires_at.isoformat(),
            ),
        )
        await db.commit()


async def find_message(
    owner_user_id: int, chat_id: int, message_id: int
) -> dict | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT * FROM messages
               WHERE owner_user_id = ? AND chat_id = ? AND message_id = ?
                 AND expires_at > ?""",
            (owner_user_id, chat_id, message_id, _now().isoformat()),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def find_message_by_msg_id(
    owner_user_id: int, message_id: int
) -> dict | None:
    # fallback: private chat deletions don't carry chat_id
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            """SELECT * FROM messages
               WHERE owner_user_id = ? AND message_id = ? AND expires_at > ?
               ORDER BY saved_at DESC LIMIT 1""",
            (owner_user_id, message_id, _now().isoformat()),
        ) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row else None


async def get_allowed_chats(owner_user_id: int) -> list[int]:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT chat_id FROM allowed_chats WHERE owner_user_id = ?",
            (owner_user_id,),
        ) as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]


async def add_allowed_chat(owner_user_id: int, chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO allowed_chats (owner_user_id, chat_id) VALUES (?, ?)",
            (owner_user_id, chat_id),
        )
        await db.commit()


async def remove_allowed_chat(owner_user_id: int, chat_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM allowed_chats WHERE owner_user_id = ? AND chat_id = ?",
            (owner_user_id, chat_id),
        )
        await db.commit()


async def clear_allowed_chats(owner_user_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM allowed_chats WHERE owner_user_id = ?",
            (owner_user_id,),
        )
        await db.commit()


async def update_message_file(
    owner_user_id: int, chat_id: int, message_id: int, file_path: str
) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """UPDATE messages SET file_path = ?
               WHERE owner_user_id = ? AND chat_id = ? AND message_id = ?""",
            (file_path, owner_user_id, chat_id, message_id),
        )
        await db.commit()


async def delete_expired() -> list[str]:
    now = _now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT file_path FROM messages WHERE expires_at <= ?", (now,)
        ) as cursor:
            rows = await cursor.fetchall()
        await db.execute("DELETE FROM messages WHERE expires_at <= ?", (now,))
        await db.commit()
    return [r["file_path"] for r in rows if r["file_path"]]

async def delete_expired() -> list[str]:
    now = _now().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT file_path FROM messages WHERE expires_at <= ?", (now,)
        ) as cursor:
            rows = await cursor.fetchall()
        await db.execute("DELETE FROM messages WHERE expires_at <= ?", (now,))
        await db.commit()
    return [r["file_path"] for r in rows if r["file_path"]]
