# IT Order Bot

Telegram bot for assigning one pending IT-team order in a group to the first team member who claims it.

## Group workflow

1. An authorized owner/manager sends exactly **Есть заказ**. The bot stays silent and opens one pending order.
2. Any group member can claim it by sending exactly one of: `я`, `мне`, `давай`, `+`.
3. The first successful claimant gets a confirmation with their Telegram mention.
4. Further claim attempts receive: **Этот заказ уже забрали. Ждите следующий.**
5. A manager can open the next order after the current one has been claimed.

Only one pending order is allowed per group at a time. Repeated manager triggers while an order is still waiting are silently ignored. Ordinary messages are ignored.

Orders are stored in PostgreSQL and survive restarts. Claims are serialized per group in the database so two people cannot win the same order.

## Authorized order creators

Initial username allowlist:
- `@dos1qqq`
- `@deanrisktaker`
- `@ziyaffd`
- `@CSObaby`

For production, configure `AUTHORIZED_CREATOR_IDS` with the four verified numeric Telegram IDs, comma-separated. When this variable is non-empty, numeric IDs take precedence and username authorization is disabled. Each manager can get their ID using `/id` after starting the bot or sending the command in the group.

Usernames are a convenient bootstrap only: they can change, so numeric IDs are safer.

## Required environment variables

- `BOT_TOKEN`: token from BotFather. Keep it in host secrets; never commit it.
- `DATABASE_URL`: PostgreSQL connection URL (Neon is supported; use SSL).
- `AUTHORIZED_CREATOR_IDS`: optional comma-separated numeric Telegram IDs for the owner/managers. Recommended before production.

## Run locally

1. Create a virtual environment.
2. Install dependencies: `pip install -r requirements.txt`.
3. Set the environment variables above.
4. Run: `python bot.py`.

## Telegram setup

1. In BotFather, run `/setprivacy`, choose this bot, and select **Disable** so it can read plain-text claim messages in the group.
2. Add the bot to the IT team's group only after configuration is complete.
3. Give the bot permission to send messages in that group.
4. Send `/id` to the bot to see your numeric Telegram ID.

## Deploy on Render

The repository includes a Render Background Worker blueprint. Create a PostgreSQL database (Neon or Render), then add `BOT_TOKEN`, `DATABASE_URL`, and (recommended) `AUTHORIZED_CREATOR_IDS` as secret environment variables. The blueprint uses a paid `starter` worker plan; check the current price in Render before deploying.

The bot uses long polling, so run only one worker instance with this bot token.
