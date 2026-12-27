# File Vault Pro bot
1. Create a bot with @BotFather and copy the token.
2. `pip install -r requirements.txt` (Python 3.11+)
3. Copy `.env.example` to `.env`, add the token and your Telegram ID (the bot shows it on /start).
4. `python bot.py`

Send documents, photos, videos or audio. Telegram's standard bot API limits each file to 20 MB.

RAR files also need the `unrar` program on the computer running the bot (Ubuntu: `sudo apt install unrar`; macOS: `brew install --cask rar`; Windows: install WinRAR and add its folder to PATH).
