import asyncio
from pathlib import Path
import unittest
from unittest.mock import AsyncMock

import nightwire


class RoutingTests(unittest.TestCase):
    def setUp(self):
        config = Path(__file__).resolve().parents[1] / "routes.example.json"
        self.core, self.connect = nightwire.load_routes(config)
        self.message = {
            "chat": {"id": self.core["chat"]},
            "message_thread_id": self.core["topic"],
            "from": {"id": self.core["writers"][0]},
            "text": "hello",
        }

    def test_routes_only_to_matching_topic(self):
        self.assertEqual(nightwire.radio_text(self.core, self.message), "[TG] hello")
        self.assertIsNone(nightwire.radio_text(self.connect, self.message))

    def test_rejects_unapproved_anonymous_and_bot_senders(self):
        variants = [
            {"from": {"id": 1}},
            {"sender_chat": {"id": self.core["chat"]}},
            {"from": {"id": self.core["writers"][0], "is_bot": True}},
        ]
        for fields in variants:
            with self.subTest(fields=fields):
                self.assertIsNone(nightwire.radio_text(self.core, self.message | fields))

    def test_enforces_byte_budget_including_prefix(self):
        available = self.core["max_bytes"] - len(nightwire.PREFIX)
        body = "é" * (available // 2) + "a" * (available % 2)
        self.assertEqual(nightwire.radio_text(self.core, self.message | {"text": body}),
                         nightwire.PREFIX + body)
        self.assertIsNone(nightwire.radio_text(self.core, self.message | {"text": body + "a"}))


class PublishingTests(unittest.IsolatedAsyncioTestCase):
    async def test_publishes_once_to_configured_telegram_topic(self):
        route = {"profile": "core", "chat": -100123, "topic": 12}
        radio = nightwire.Radio(route)
        radio.receive(1, "Station: hello")
        radio.receive(1, "Station: hello")
        radio.receive(2, "Station: [TG] echo")
        self.assertEqual(radio.incoming.qsize(), 1)

        sent = asyncio.Event()
        telegram = AsyncMock()
        telegram.call.side_effect = lambda *args, **kwargs: sent.set()
        publisher = asyncio.create_task(nightwire.publish(telegram, radio))
        try:
            await asyncio.wait_for(sent.wait(), timeout=2)
            telegram.call.assert_awaited_once_with(
                "sendMessage", chat_id=route["chat"], message_thread_id=route["topic"],
                text="Station: hello",
            )
        finally:
            publisher.cancel()
            await asyncio.gather(publisher, return_exceptions=True)

class StartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_active_webhook_stops_before_opening_radios(self):
        from unittest.mock import patch

        telegram = AsyncMock()
        telegram.call.return_value = {"url": "https://example.com/hook"}
        with patch.object(nightwire, "Telegram", return_value=telegram):
            with patch.object(nightwire, "Radio") as radio:
                with self.assertLogs("nightwire", level="ERROR"):
                    with self.assertRaisesRegex(RuntimeError, "active webhook"):
                        await nightwire.run([{}], "unused")
        radio.assert_not_called()
        telegram.call.assert_awaited_once_with("getWebhookInfo")

    async def test_poll_acknowledges_old_updates_and_forwards_current_text(self):
        from unittest.mock import patch

        radio = AsyncMock()
        radio.route = {"profile": "core", "chat": -100123, "writers": [42], "max_bytes": 100}
        message = {"chat": {"id": -100123}, "from": {"id": 42}, "text": "hello"}
        telegram = AsyncMock()
        telegram.call.side_effect = [
            [{"update_id": 8, "message": message | {"date": 99}},
             {"update_id": 9, "message": message | {"date": 100}}],
            asyncio.CancelledError(),
        ]
        with patch.object(nightwire.asyncio, "sleep", new_callable=AsyncMock):
            with self.assertRaises(asyncio.CancelledError):
                await nightwire.poll(telegram, [radio], started_at=100)
        radio.send.assert_awaited_once_with("[TG] hello")
        telegram.call.assert_awaited_with(
            "getUpdates", timeout=20, allowed_updates=["message"], offset=10,
        )
