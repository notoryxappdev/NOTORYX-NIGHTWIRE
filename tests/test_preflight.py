from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, call

import preflight


class SerialTests(unittest.TestCase):
    def test_rejects_missing_and_regular_paths(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test-device"
            with self.assertRaisesRegex(ValueError, "unavailable"):
                preflight.check_serial(path)
            path.touch()
            with self.assertRaisesRegex(ValueError, "character device"):
                preflight.check_serial(path)


class TelegramTests(unittest.IsolatedAsyncioTestCase):
    async def test_checks_shared_forum_once(self):
        telegram = AsyncMock()
        telegram.call.side_effect = [{"url": ""}, {"type": "supergroup", "is_forum": True}]
        await preflight.check_telegram(telegram, [
            {"profile": "core", "chat": -123, "topic": 10},
            {"profile": "connect", "chat": -123, "topic": 11},
        ])
        self.assertEqual(telegram.call.await_args_list, [
            call("getWebhookInfo"), call("getChat", chat_id=-123),
        ])

    async def test_stops_before_chat_lookup_when_webhook_is_active(self):
        telegram = AsyncMock()
        telegram.call.return_value = {"url": "https://example.com"}
        with self.assertRaisesRegex(ValueError, "active webhook"):
            await preflight.check_telegram(telegram, [{"profile": "core", "chat": -123}])
        telegram.call.assert_awaited_once_with("getWebhookInfo")

    async def test_rejects_topic_on_regular_group(self):
        telegram = AsyncMock()
        telegram.call.side_effect = [{"url": ""}, {"type": "group"}]
        with self.assertRaisesRegex(ValueError, "requires a forum group"):
            await preflight.check_telegram(telegram, [
                {"profile": "core", "chat": -123, "topic": 10},
            ])
