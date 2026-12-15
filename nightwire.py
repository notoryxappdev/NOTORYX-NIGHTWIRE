"""Standalone Telegram and mesh text bridge."""
import argparse
import asyncio
from collections import OrderedDict
import json
import logging
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

LOG = logging.getLogger("nightwire")
PREFIX = "[TG] "


def load_routes(path):
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON at line {error.lineno}, column {error.colno}") from error
    except UnicodeDecodeError as error:
        raise ValueError("Configuration must be UTF-8") from error
    if not isinstance(config, dict) or set(config) != {"routes"}:
        raise ValueError("Configuration must contain only a routes field")
    routes = config["routes"]
    if not isinstance(routes, list) or not routes:
        raise ValueError("Configure at least one route")
    ports, destinations = set(), set()
    required = {"serial", "profile", "channel", "chat", "writers", "max_bytes"}
    for index, route in enumerate(routes, start=1):
        if not isinstance(route, dict):
            raise ValueError(f"Route {index} must be an object")
        missing = required.difference(route)
        if missing:
            raise ValueError(f"Route {index} is missing: {', '.join(sorted(missing))}")
        if set(route).difference(required | {"topic"}):
            raise ValueError(f"Route {index} has an unrecognized field")
        port, profile = route["serial"], route["profile"]
        channel, chat = route["channel"], route["chat"]
        topic, users = route.get("topic"), route["writers"]
        limit = route["max_bytes"]
        if profile not in ("core", "connect") or not isinstance(port, str) or not port.strip() or "\x00" in port:
            raise ValueError("Select core or connect and specify a USB serial device")
        if type(channel) is not int or channel < 0 or type(chat) is not int or chat >= 0:
            raise ValueError("Channel must be a nonnegative index and chat a negative group ID")
        if topic is not None and (type(topic) is not int or topic < 1):
            raise ValueError("Topic must be a positive thread ID")
        if not isinstance(users, list) or any(type(user) is not int or user < 1 for user in users):
            raise ValueError("Writers must be a list of numeric Telegram user IDs")
        if type(limit) is not int or not 16 <= limit <= 120:
            raise ValueError("max_bytes must be between 16 and 120")
        device = Path(port).resolve()
        if device in ports or (chat, topic) in destinations:
            raise ValueError("Each route requires a separate radio and Telegram destination")
        ports.add(device)
        destinations.add((chat, topic))
    return routes


def radio_text(route, message):
    if message.get("chat", {}).get("id") != route["chat"]:
        return None
    if message.get("message_thread_id") != route.get("topic") or message.get("sender_chat"):
        return None
    sender = message.get("from", {})
    body = message.get("text", "").strip()
    if sender.get("is_bot") or sender.get("id") not in route["writers"]:
        return None
    if not body or body.startswith(("/", PREFIX)):
        return None
    payload = PREFIX + body
    if len(payload.encode("utf-8")) > route["max_bytes"]:
        return None
    return payload


class TelegramRateLimit(RuntimeError):
    def __init__(self, seconds):
        super().__init__("Telegram rate limit")
        self.seconds = seconds


class Telegram:
    def __init__(self, token):
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise ValueError("Set NIGHTWIRE_BOT_TOKEN to a Telegram bot token")
        self.endpoint = f"https://api.telegram.org/bot{token}/"

    async def call(self, method, **payload):
        def send():
            request = Request(
                self.endpoint + method,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            try:
                with urlopen(request, timeout=30) as response:
                    result = json.load(response)
            except HTTPError as error:
                if error.code != 429:
                    raise
                with error:
                    try:
                        result = json.load(error)
                    except (ValueError, UnicodeError):
                        result = {}
                seconds = result.get("parameters", {}).get("retry_after", 5)
                if type(seconds) is not int or seconds < 1:
                    seconds = 5
                raise TelegramRateLimit(seconds) from None
            if not result.get("ok"):
                raise RuntimeError("Telegram rejected the request")
            return result["result"]

        try:
            return await asyncio.to_thread(send)
        except TelegramRateLimit as limit:
            LOG.warning("Telegram rate limited %s; waiting %s seconds", method, limit.seconds)
            await asyncio.sleep(limit.seconds)
        try:
            return await asyncio.to_thread(send)
        except TelegramRateLimit as limit:
            await asyncio.sleep(limit.seconds)
            raise


class Radio:
    def __init__(self, route):
        self.route = route
        self.incoming = asyncio.Queue(maxsize=128)
        self.recent = OrderedDict()
        self.client = None

    def receive(self, key, body):
        if not isinstance(body, str) or not body.strip() or body.startswith(PREFIX):
            return
        # MeshCore supplies the sender label inline.
        if body.partition(": ")[2].startswith(PREFIX):
            return
        now = time.monotonic()
        while self.recent and (now - next(iter(self.recent.values())) > 120
                               or len(self.recent) >= 256):
            self.recent.popitem(last=False)
        if key in self.recent:
            return
        try:
            self.incoming.put_nowait(body)
        except asyncio.QueueFull:
            LOG.warning("%s receive queue is full", self.route["profile"])
            return
        self.recent[key] = now

    async def open(self):
        channel, port = self.route["channel"], self.route["serial"]
        if self.route["profile"] == "core":
            from meshcore import EventType, MeshCore

            self.error_type = EventType.ERROR
            self.client = await MeshCore.create_serial(port)
            if self.client is None:
                raise RuntimeError("MeshCore radio connection failed")

            async def on_channel(event):
                message = event.payload or {}
                body = message.get("text")
                if isinstance(body, str) and message.get("channel_idx") == channel:
                    self.receive((message.get("sender_timestamp"), body), body)

            self.client.subscribe(EventType.CHANNEL_MSG_RECV, on_channel)
            await self.client.start_auto_message_fetching()
        else:
            from meshtastic.serial_interface import SerialInterface
            from pubsub import pub

            loop = asyncio.get_running_loop()

            def on_text(packet, interface):
                if interface is not self.client or packet.get("channel", 0) != channel:
                    return
                if packet.get("to") != 0xFFFFFFFF:
                    return
                body = packet.get("decoded", {}).get("text")
                sender = packet.get("from")
                if sender == interface.myInfo.my_node_num or not isinstance(body, str):
                    return
                loop.call_soon_threadsafe(self.receive, (sender, packet.get("id"), body), body)

            self.client = await asyncio.to_thread(SerialInterface, devPath=port)
            self.listener = on_text
            pub.subscribe(on_text, "meshtastic.receive.text")

    async def send(self, body):
        channel = self.route["channel"]
        if self.route["profile"] == "core":
            result = await self.client.commands.send_chan_msg(channel, body)
            if result is None or result.type == self.error_type:
                raise RuntimeError("MeshCore rejected message")
        else:
            await asyncio.to_thread(self.client.sendText, body, channelIndex=channel)

    async def close(self):
        if self.client is None:
            return
        if self.route["profile"] == "core":
            try:
                await self.client.stop_auto_message_fetching()
            finally:
                await self.client.disconnect()
        else:
            from pubsub import pub

            if hasattr(self, "listener"):
                pub.unsubscribe(self.listener, "meshtastic.receive.text")
            await asyncio.to_thread(self.client.close)


async def publish(telegram, radio):
    route = radio.route
    target = {"chat_id": route["chat"]}
    if route.get("topic") is not None:
        target["message_thread_id"] = route["topic"]
    while True:
        body = await radio.incoming.get()
        try:
            await telegram.call("sendMessage", text=body, **target)
            LOG.info("%s text accepted by Telegram", route["profile"])
        except Exception as error:
            LOG.warning("%s Telegram send failed (%s)", route["profile"], type(error).__name__)
        await asyncio.sleep(1)


async def poll(telegram, radios, started_at):
    offset = None
    while True:
        query = {"timeout": 20, "allowed_updates": ["message"]}
        if offset is not None:
            query["offset"] = offset
        try:
            updates = await telegram.call("getUpdates", **query)
        except Exception as error:
            LOG.warning("Telegram poll failed (%s)", type(error).__name__)
            await asyncio.sleep(5)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message", {})
            if message.get("date", 0) < started_at:
                continue
            for radio in radios:
                body = radio_text(radio.route, message)
                if body is None:
                    continue
                try:
                    await radio.send(body)
                    LOG.info("%s text handed to radio client", radio.route["profile"])
                except Exception as error:
                    LOG.warning("%s radio send failed (%s)", radio.route["profile"], type(error).__name__)
                await asyncio.sleep(2)


async def run(routes, token):
    telegram = Telegram(token)
    started_at = int(time.time())
    webhook = await telegram.call("getWebhookInfo")
    if webhook.get("url"):
        LOG.error("This bot has an active webhook. Use a dedicated bot for NIGHTWIRE.")
        raise RuntimeError("Telegram bot has an active webhook")
    radios = [Radio(route) for route in routes]
    try:
        for radio in radios:
            await radio.open()
            LOG.info("%s radio opened", radio.route["profile"])
        async with asyncio.TaskGroup() as group:
            for radio in radios:
                group.create_task(publish(telegram, radio))
            group.create_task(poll(telegram, radios, started_at))
    finally:
        for radio in radios:
            try:
                await radio.close()
            except Exception as error:
                LOG.warning("Radio cleanup failed (%s)", type(error).__name__)


def main():
    parser = argparse.ArgumentParser(description="NOTORYX NIGHTWIRE")
    parser.add_argument("command", choices=["check", "run"])
    parser.add_argument("config")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        routes = load_routes(args.config)
        if args.command == "check":
            print(f"Configuration valid: {len(routes)} route(s)")
            return
    except ValueError as error:
        parser.exit(1, f"Configuration error: {error}\n")
    except OSError as error:
        parser.exit(1, f"Configuration read failed ({type(error).__name__})\n")
    token = os.environ.get("NIGHTWIRE_BOT_TOKEN", "")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        parser.exit(1, "Set NIGHTWIRE_BOT_TOKEN to a Telegram bot token\n")
    try:
        asyncio.run(run(routes, token))
    except KeyboardInterrupt:
        return
    except Exception as error:
        parser.exit(1, f"Bridge stopped ({type(error).__name__})\n")


if __name__ == "__main__":
    main()
