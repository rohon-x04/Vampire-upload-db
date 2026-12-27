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
