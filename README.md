Kink Auto-Drain Bot
Simple Discord bot for logging tributes and auto-escalating when timers expire.

Features (v1)
/tribute amount — log a tribute and reset 24h timer
/balance — check total + time left
Background timer check every 5 minutes (marks restricted when expired)
Setup
Create a bot at https://discord.com/developers/applications
Copy .env.example to .env and add your token
Install dependencies:
pip install -r requirements.txt
Run locally:
python bot.py
GitHub + Railway
Create a new repo on GitHub and push this folder.
On Railway: New Project → Deploy from GitHub repo.
Add environment variable DISCORD_TOKEN in Railway settings.
Railway will detect Python and run it (or set start command to python bot.py).
Next steps you can add
Actual role add/remove on expiry
Public escalation messages
Configurable timer hours
Webhook for automatic payment detection
