from io import BytesIO
import json
import unittest
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError

import nightwire


def throttled(seconds):
    body = json.dumps({"ok": False, "parameters": {"retry_after": seconds}})
    return HTTPError("https://example.com", 429, "Too Many Requests", {}, BytesIO(body.encode()))


class TelegramRateLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_waits_and_retries_explicit_rate_limit_once(self):
        client = nightwire.Telegram("123:example")
        response = BytesIO(b'{"ok": true, "result": true}')
        with patch.object(nightwire, "urlopen", side_effect=[throttled(7), response]) as request:
            with patch.object(nightwire.asyncio, "sleep", new_callable=AsyncMock) as sleep:
                self.assertTrue(await client.call("sendMessage", chat_id=-123, text="test"))
        sleep.assert_awaited_once_with(7)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[0].data,
                         request.call_args_list[1].args[0].data)

    async def test_does_not_retry_ambiguous_timeout(self):
        client = nightwire.Telegram("123:example")
        with patch.object(nightwire, "urlopen", side_effect=TimeoutError) as request:
            with self.assertRaises(TimeoutError):
                await client.call("sendMessage", chat_id=-123, text="test")
        request.assert_called_once()
