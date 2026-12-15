"""Check a NIGHTWIRE bench setup without opening radios or sending messages."""
import argparse
import asyncio
import os
from pathlib import Path
import stat

from nightwire import Telegram, load_routes


def check_serial(path):
    device = Path(path)
    try:
        mode = device.stat().st_mode
    except OSError as error:
        raise ValueError(f"USB device is unavailable: {device}") from error
    if not stat.S_ISCHR(mode):
        raise ValueError(f"USB path is not a character device: {device}")
    if not os.access(device, os.R_OK | os.W_OK):
        raise ValueError(f"Read/write access is required: {device}")


async def check_telegram(telegram, routes):
    webhook = await telegram.call("getWebhookInfo")
    if webhook.get("url"):
        raise ValueError("Bot has an active webhook. Use a dedicated polling bot.")
    chats = {chat_id: await telegram.call("getChat", chat_id=chat_id)
             for chat_id in dict.fromkeys(route["chat"] for route in routes)}
    for route in routes:
        chat = chats[route["chat"]]
        if chat.get("type") not in {"group", "supergroup"}:
            raise ValueError(f"{route['profile']}: Telegram destination must be a group")
        if route.get("topic") is not None and not chat.get("is_forum"):
            raise ValueError(f"{route['profile']}: the configured topic requires a forum group")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config")
    args = parser.parse_args()
    try:
        routes = load_routes(args.config)
        for route in routes:
            check_serial(route["serial"])
        telegram = Telegram(os.environ.get("NIGHTWIRE_BOT_TOKEN", ""))
        asyncio.run(check_telegram(telegram, routes))
    except ValueError as error:
        parser.exit(1, f"Preflight failed: {error}\n")
    except Exception as error:
        parser.exit(1, f"Preflight failed ({type(error).__name__})\n")

    print(f"Preflight passed for {len(routes)} route(s). Continue with a live round trip.")


if __name__ == "__main__":
    main()
