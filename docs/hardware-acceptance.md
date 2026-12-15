# Live radio acceptance tests

Use a dedicated Telegram bot and test group, a USB radio connected to NIGHTWIRE, and a second radio to observe actual over-the-air traffic. Test Core with a MeshCore companion and Connect with a Meshtastic radio. For each run, record host OS, radio models, firmware versions, SDK versions, and Git commit. Start with one route and then repeat with both routes configured.

Run `python preflight.py routes.json` from the Linux bridge host with the dedicated bot token set in its environment. Preflight checks serial-device permissions, webhook status, group access, and whether destinations configured with a topic are forum groups. The round trip below verifies the exact topic, bot message reception, radio binding, and RF delivery.

| Check | How to run it | Pass condition |
| --- | --- | --- |
| Radio → Telegram | Send a unique marker from the second radio on the configured channel. | Exactly one copy appears in the assigned Telegram destination. |
| Telegram → radio | Send a different unique marker from an allowlisted user. | The second radio receives it on the expected channel with the [TG] prefix. |
| Permissions | Send a marker from an unlisted user, then from an unrelated group or topic. | Neither marker appears on the second radio. |
| Route isolation | With both routes running, send one marker through each. | Each marker reaches only its assigned radio channel and Telegram destination. |
| Restart | Stop the bridge, send a marker to Telegram, wait two seconds, restart, and send a fresh marker after startup. | Only the new marker is heard over the air. |
| Webhook | Use a disposable bot with a webhook already configured. Attempt to start NIGHTWIRE and inspect the webhook configuration afterward. | Startup exits before opening radios and the webhook remains configured. |

Record the actual result and log timestamp for each check. A line saying the SDK accepted text is evidence of a local handoff. Use the second radio to verify RF reception.
