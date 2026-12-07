import asyncio
import html
import logging
import os

import asyncpg
from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatType, ParseMode
from aiogram.filters import Command
from aiogram.types import BotCommand, Message

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("it-order-bot")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN") or os.environ["BOT_TOKEN"]
DATABASE_URL = os.environ["DATABASE_URL"]

# Username bootstrap list. For production-grade authorization, switch to
# verified Telegram numeric IDs once the managers have run /id.
AUTHORIZED_CREATORS = {
    "dos1qqq",
    "deanrisktaker",
    "ziyaffd",
    "csobaby",
}
# If numeric IDs are configured, they take precedence over usernames.
AUTHORIZED_CREATOR_IDS = {
    int(value.strip())
    for value in os.getenv("AUTHORIZED_CREATOR_IDS", "").split(",")
    if value.strip().isdigit()
}
CLAIM_WORDS = {"я", "мне", "давай", "+"}

router = Router()
db: asyncpg.Pool | None = None


async def init_db(pool: asyncpg.Pool) -> None:
    await pool.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id BIGSERIAL PRIMARY KEY,
            chat_id BIGINT NOT NULL,
            created_by BIGINT NOT NULL,
            created_by_username TEXT,
            status TEXT NOT NULL DEFAULT 'open'
                CHECK (status IN ('open', 'claimed')),
            claimed_by BIGINT,
            claimed_by_username TEXT,
            claimed_by_name TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            claimed_at TIMESTAMPTZ
        )
    """)
    # MVP intentionally allows only one unclaimed order in a group at a time.
    await pool.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS one_open_order_per_chat
        ON orders (chat_id) WHERE status = 'open'
    """)
    await pool.execute("""
        CREATE INDEX IF NOT EXISTS orders_by_chat_and_id
        ON orders (chat_id, id DESC)
    """)


def normalize_text(value: str) -> str:
    return value.strip().casefold()


def username_of(message: Message) -> str:
    return (message.from_user.username or "").lstrip("@").casefold()


def is_group(message: Message) -> bool:
    return message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}


def is_authorized_creator(message: Message) -> bool:
    user = message.from_user
    if user is None:
        return False
    if AUTHORIZED_CREATOR_IDS:
        return user.id in AUTHORIZED_CREATOR_IDS
    return username_of(message) in AUTHORIZED_CREATORS


@router.message(Command("start"))
async def start(message: Message) -> None:
    await message.answer(
        "Бот распределения заказов IT-команды готов.\n"
        "Команда /id покажет ваш Telegram ID."
    )


@router.message(Command("id"))
async def show_id(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    username = f"@{user.username}" if user.username else "не задан"
    await message.answer(
        f"Ваш Telegram ID: <code>{user.id}</code>\n"
        f"Username: {html.escape(username)}"
    )


@router.message(Command("help"))
async def help_command(message: Message) -> None:
    await message.answer(
        "Менеджер открывает заказ сообщением «Есть заказ». "
        "Первый участник, который напишет ровно «я», «мне», «давай» или «+», "
        "получит его. Команда /id показывает ваш Telegram ID."
    )


@router.message()
async def handle_group_message(message: Message) -> None:
    if not is_group(message) or message.from_user is None or not message.text:
        return

    text = normalize_text(message.text)
    username = username_of(message)
    user = message.from_user

    if text == "есть заказ" and is_authorized_creator(message):
        # Keep the chat quiet. Do not create a second open order while one waits.
        await db.execute(
            """
            INSERT INTO orders (chat_id, created_by, created_by_username)
            VALUES ($1, $2, $3)
            ON CONFLICT (chat_id) WHERE status = 'open' DO NOTHING
            """,
            message.chat.id,
            user.id,
            username or None,
        )
        log.info("Order-open message received in chat %s from %s", message.chat.id, user.id)
        return

    if text not in CLAIM_WORDS:
        return

    # Serialize claims per group. The first transaction claims the order;
    # anyone arriving next waits, then sees the committed claimed status.
    async with db.acquire() as conn:
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock($1)", message.chat.id)
            order = await conn.fetchrow(
                """
                SELECT id FROM orders
                WHERE chat_id = $1 AND status = 'open'
                ORDER BY id
                LIMIT 1
                FOR UPDATE
                """,
                message.chat.id,
            )
            if order is not None:
                await conn.execute(
                    """
                    UPDATE orders
                    SET status = 'claimed',
                        claimed_by = $2,
                        claimed_by_username = $3,
                        claimed_by_name = $4,
                        claimed_at = NOW()
                    WHERE id = $1
                    """,
                    order["id"],
                    user.id,
                    username or None,
                    user.full_name,
                )
                claimed_order_id = order["id"]
            else:
                claimed_order_id = None
                last_order = await conn.fetchrow(
                    """
                    SELECT status FROM orders
                    WHERE chat_id = $1
                    ORDER BY id DESC
                    LIMIT 1
                    """,
                    message.chat.id,
                )

    if claimed_order_id is None:
        if last_order and last_order["status"] == "claimed":
            await message.reply("Этот заказ уже забрали. Ждите следующий.")
        else:
            await message.reply("Сейчас нет свободных заказов.")
        return

    display_name = user.full_name or (f"@{username}" if username else "Участник")
    mention = f'<a href="tg://user?id={user.id}">{html.escape(display_name)}</a>'
    await message.answer(
        f"<b>Заказ № {claimed_order_id}</b>\n\n"
        f"Воркер: {mention}\n\n"
        "Закреплён до окончания работ над клиентом\n"
        "Статус: ✅",
        parse_mode=ParseMode.HTML,
    )


async def main() -> None:
    global db
    db_url = DATABASE_URL
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql://", 1)

    db = await asyncpg.create_pool(
        dsn=db_url,
        min_size=1,
        max_size=5,
        command_timeout=30,
        server_settings={"application_name": "it-order-bot"},
    )
    await init_db(db)

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)
    await bot.set_my_commands([
        BotCommand(command="start", description="Информация о боте"),
        BotCommand(command="id", description="Показать Telegram ID"),
        BotCommand(command="help", description="Как распределяются заказы"),
    ])

    try:
        log.info("IT Order Bot is starting")
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
