"""Exercise NIGHTWIRE routing against simulated radios and a simulated Telegram bot."""
import asyncio
from pathlib import Path

import nightwire


class SimulatedRadio(nightwire.Radio):
    async def send(self, body):
        self.sent = body


class SimulatedTelegram:
    def __init__(self, updates, expected_posts):
        self.updates = updates
        self.expected_posts = expected_posts
        self.posts = []
        self.ready = asyncio.Event()
        self.acknowledged = asyncio.Event()

    async def call(self, method, **data):
        if method == "sendMessage":
            self.posts.append(data)
            if len(self.posts) == self.expected_posts:
                self.ready.set()
            return True
        if method != "getUpdates":
            raise RuntimeError(f"Unexpected simulated API call {method}")
        if "offset" not in data:
            return self.updates
        if data["offset"] != len(self.updates) + 1:
            raise RuntimeError("Unexpected update offset")
        self.acknowledged.set()
        await asyncio.Future()


async def simulate():
    routes = nightwire.load_routes(Path(__file__).with_name("routes.example.json"))
    radios = [SimulatedRadio(route) for route in routes]
    updates = []
    for index, radio in enumerate(radios, start=1):
        route = radio.route
        radio.receive(index, f"{route['profile']} radio: hello Telegram")
        radio.receive(index, f"{route['profile']} radio: hello Telegram")
        updates.append({
            "update_id": index,
            "message": {
                "date": 100,
                "chat": {"id": route["chat"]},
                "message_thread_id": route.get("topic"),
                "from": {"id": route["writers"][0]},
                "text": f"hello {route['profile']} radio",
            },
        })

    telegram = SimulatedTelegram(updates, expected_posts=len(radios))
    async with asyncio.TaskGroup() as tasks:
        workers = [tasks.create_task(nightwire.publish(telegram, radio)) for radio in radios]
        workers.append(tasks.create_task(nightwire.poll(telegram, radios, started_at=100)))
        async with asyncio.timeout(10):
            await telegram.ready.wait()
            await telegram.acknowledged.wait()
        for worker in workers:
            worker.cancel()

    for radio in radios:
        profile = radio.route["profile"]
        if getattr(radio, "sent", None) != f"[TG] hello {profile} radio":
            raise RuntimeError(f"Wrong text received by {profile} simulator")
        posts = [post for post in telegram.posts if post["chat_id"] == radio.route["chat"]
                 and post.get("message_thread_id") == radio.route.get("topic")]
        if [post["text"] for post in posts] != [f"{profile} radio: hello Telegram"]:
            raise RuntimeError(f"Wrong Telegram destination or text for {profile}")
        print(f"{profile}: both directions passed")


if __name__ == "__main__":
    asyncio.run(simulate())
