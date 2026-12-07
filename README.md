# IT Order Bot

Telegram bot for assigning incoming IT-team orders to the first available team member.

## How it works

- One of the configured owner/managers sends **Есть заказ** in the group. The bot silently opens an order.
- Any group member can claim the oldest open order by sending exactly one of: `я`, `мне`, `давай`, `+`.
- The first successful claim wins. The bot announces who got the order.
- Later claims are assigned to the next open order, if one exists; otherwise the bot says there are no free orders.
- Orders are stored in PostgreSQL and survive restarts.

## Authorized order creators

Configured in `bot.py` by Telegram username:
- `@dos1qqq`
- `@deanrisktaker`
- `@ziyaffd`
- `@CSObaby`

Usernames are case-insensitive. For stronger long-term authorization, replace these with verified numeric Telegram user IDs before production use.

## Required environment variables

- `BOT_TOKEN`: token from BotFather. Keep it in host secrets; never commit it.
- `DATABASE_URL`: PostgreSQL connection URL (Neon is supported; use SSL).

## Run locally

1. Create a virtual environment.
2. Install dependencies: `pip install -r requirements.txt`.
3. Set `BOT_TOKEN` and `DATABASE_URL` in your environment (or a local, untracked `.env` file and load it with your preferred tool).
4. Run: `python bot.py`.

## Telegram setup

1. In BotFather, run `/setprivacy`, choose this bot, and select **Disable** so it can read plain-text claim messages in the group.
2. Add the bot to the IT team's group after configuration is complete.
3. The bot needs permission to send messages in that group.
4. Send `/id` to the bot to see your numeric Telegram ID.

## Deploy on Render

This repository includes a Render Background Worker blueprint. Create a PostgreSQL database (Neon or Render), then add `BOT_TOKEN` and `DATABASE_URL` as secret environment variables. The blueprint uses a paid `starter` worker plan; confirm the plan and price in Render before deploying.

The bot uses long polling, so do not run multiple worker instances with the same token.
