<div align="center">

# 🦇 𝐕𝚨𝐌𝚸𝚰𝐑𝚬 · File Vault Bot

**Upload. Unlock. Convert. Merge. Store.**

![Python](https://img.shields.io/badge/Python-3.11+-8B0000?style=for-the-badge&logo=python&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-Bot-111111?style=for-the-badge&logo=telegram)
![Private](https://img.shields.io/badge/Access-Owner_only-8B0000?style=for-the-badge)

</div>

---

## ✨ Features

| | |
|---|---|
| 📤 **Bulk upload** | Up to 200 files per batch |
| 🗜 **Archives** | ZIP, RAR, 7z, TAR, GZ, BZ2, XZ |
| 🔐 **Locked files** | Asks for your password |
| 🔄 **Convert** | JSON, JSONL, YAML, CSV, TSV, Excel, TXT, XML, Markdown, SQL, SQLite, Parquet, HTML |
| 🔗 **Merge** | One JSON, TXT, CSV, Excel or PDF |
| 🗄 **Database** | MongoDB, PostgreSQL, Firestore, Realtime DB |
| 🧰 **Tools** | Stats, search, preview, fields, split, dedupe, clean, undo, checksums, ZIP originals |

## 🧭 Flow

```mermaid
flowchart LR
  A[📤 Upload] --> B[⚙️ Process] --> C{Action}
  C --> D[🔄 Export]
  C --> E[🔗 Merge]
  C --> F[🗄 Database]
```

## 🚀 Quick start

```bash
git clone https://github.com/rohon-x04/Vampire-upload-db.git
cd Vampire-upload-db
pip install -r requirements.txt
cp .env.example .env   # add BOT_TOKEN and ALLOWED_IDS
python bot.py
```

Get the token from [@BotFather](https://t.me/BotFather). The bot shows your ID on `/start`.
RAR support also needs the `unrar` program.

## 🐘 Big files (local Bot API server)

1. Get `api_id` and `api_hash` from [my.telegram.org](https://my.telegram.org).
2. Add `TELEGRAM_API_ID` and `TELEGRAM_API_HASH` to `.env`.
3. Open `https://api.telegram.org/bot<TOKEN>/logOut` once.
4. Run `docker compose up -d`.

Uploads can then be up to 2000 MB. `MAX_FILE_MB` (default 500) and `MAX_UNZIP_MB` (default 200) set the bot's own limits. Files are processed in memory, so match them to your RAM.

## ☁️ Deployment

The bot uses polling, so run it as a **worker**, not a web service. Run **only one copy** per token. Render and Heroku charge for always-on workers.

<details>
<summary><b>🟣 Render</b></summary>

1. Push this repo to GitHub.
2. In Render choose **New → Blueprint** and select the repo.
3. Enter `BOT_TOKEN` and `ALLOWED_IDS`, then apply.
</details>

<details>
<summary><b>🟪 Heroku</b></summary>

```bash
heroku login
heroku create my-vampire-bot
heroku config:set BOT_TOKEN=xxx ALLOWED_IDS=123
git push heroku main
heroku ps:scale worker=1
heroku logs --tail
```
RAR extraction is not set up on this option.
</details>

<details>
<summary><b>🖥 VPS (Ubuntu 24.04, systemd)</b></summary>

```bash
sudo apt update && sudo apt install -y git python3-venv unar
git clone https://github.com/rohon-x04/Vampire-upload-db.git
cd Vampire-upload-db
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env

sudo tee /etc/systemd/system/vampire.service >/dev/null <<UNIT
[Unit]
Description=Vampire File Bot
After=network-online.target
[Service]
User=$USER
WorkingDirectory=$PWD
ExecStart=$PWD/.venv/bin/python bot.py
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable --now vampire
journalctl -u vampire -f
```
</details>

<details>
<summary><b>🐳 Docker</b></summary>

```bash
docker build -t vampire-bot .
docker run -d --restart unless-stopped --env-file .env vampire-bot
```
Leave `BOT_API_URL` empty here. For big files use `docker compose up -d` instead.
</details>

<details>
<summary><b>📱 Termux</b></summary>

```bash
pkg install -y python git rust binutils
git clone https://github.com/rohon-x04/Vampire-upload-db.git
cd Vampire-upload-db
pip install -r requirements.txt
cp .env.example .env && nano .env
python bot.py
```
Some packages (pandas, pyarrow) often fail to build on Android. A VPS is more reliable.
</details>

## 🎮 Commands

| Command | Action |
|---|---|
| `/start` | New batch |
| `/menu` | Open the panel |
| `/skip` | Skip a locked file |
| `/help` | Guide |

## ⚠️ Limits

- Without the local server: 20 MB per download and 50 MB per upload.
- The queue and history are kept in memory and reset on restart.
- Never commit `.env` or Firebase service account files.

<div align="center">

Made by [**rohon-x04**](https://github.com/rohon-x04) 🖤

</div>
