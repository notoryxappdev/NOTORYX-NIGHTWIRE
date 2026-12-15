# NOTORYX NIGHTWIRE

From the mesh to the group chat.

Standalone Python 3.11+ prototype for relaying text between Telegram groups and NOTORYX Core or NOTORYX Connect radio channels. Each route has its own USB radio and group or forum topic. This project uses the upstream radio SDKs and Telegram Bot API.

## Setup

1. Use a dedicated Telegram bot. Add it to the destination group and configure it to receive ordinary group messages. Run one NIGHTWIRE instance per bot. Startup checks for an active webhook and exits if one is configured. During polling, messages dated before the startup second are acknowledged without forwarding them to the radio. Keep the host clock synchronized.
2. Configure a dedicated USB radio and channel for each route. Core uses a MeshCore companion. Connect uses a Meshtastic radio with its host API enabled. Only choose channels you intend to expose to the specified group. Everyone with access to the Telegram destination can read forwarded text.
3. Copy `routes.example.json` to `routes.json`. Replace the sample serial paths, channel indices, group and topic IDs, and authorized Telegram user IDs. Omit `topic` for a regular group. Remove either route for a single-radio setup. Set `writers` to an empty list for radio-to-Telegram only.
4. Install the SDK or SDKs you need in a virtual environment. Set `NIGHTWIRE_BOT_TOKEN` in the service environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install meshcore meshtastic
python nightwire.py check routes.json
python nightwire.py run routes.json
```

## Prototype scope

Activity appears in the terminal. Text that exceeds the configured UTF-8 byte limit is skipped. Telegram messages use a short origin prefix to suppress echoes. The bridge reports SDK acceptance rather than over-the-air delivery. A failed send is logged and dropped. There is no persistent queue or radio reconnect supervisor. Test each direction with a second radio on a dedicated test channel before using it with a group. Radio and live Telegram integration are unverified.

## Upstream interfaces

- https://github.com/meshcore-dev/meshcore_py
- https://github.com/meshtastic/python
- https://core.telegram.org/bots/api
