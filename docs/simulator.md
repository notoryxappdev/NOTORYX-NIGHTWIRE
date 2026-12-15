# Try NIGHTWIRE without radios

Run `python simulate.py` from the repository checkout with Python 3.11 or newer. The simulator reads the example routes and exercises both directions through the actual bridge logic using in-memory Telegram and radio adapters. It checks route destinations, duplicate suppression, and Telegram update acknowledgment. It needs no internet connection, bot token, or radio SDK.
