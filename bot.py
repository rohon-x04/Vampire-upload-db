import asyncio, hashlib, io, json, logging, os, zipfile
from dotenv import load_dotenv
from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as KB, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)
load_dotenv()
import converter, database, features, merger

logging.basicConfig(level=logging.WARNING)
ALLOWED = {int(x) for x in os.environ["ALLOWED_IDS"].split(",")}
API = os.getenv("BOT_API_URL", "").rstrip("/")  # your local Bot API server
MAX_MB = int(os.getenv("MAX_FILE_MB", "500")) if API else 20
MAX_FILES, MAX_SIZE = 200, MAX_MB * 1024 * 1024

def menu(*rows):
    return KB([[Btn(t, callback_data=c) for t, c in row] for row in rows])

CANCEL = [("✖️ Cancel", "reset")]
COLLECT = menu([("✅ Done, process files", "done")], CANCEL)
FORMATS = menu([("📤 Convert & export", "m:export"), ("🗄 Database", "dbmenu")],
               [("📊 Stats", "stats"), ("📁 Files", "files:0")],
               [("👁 Preview", "preview"), ("🔍 Search", "search")],
               [("🧹 Remove duplicates", "dedupe"), ("🔗 Merge files", "m:merge")],
               [("🧼 Remove empty", "clean"), ("↩️ Undo", "undo")],
               [("🔐 Checksums", "sums"), ("🕘 History", "history")],
               [("🧬 Fields", "schema"), ("✂️ Split 1000", "split")],
               [("🗜 ZIP originals", "zip")],
               [("🔄 New batch", "reset"), ("✖️ Close", "close")])
BACK = [("⬅️ Back", "home")]
EXPORTS = menu([("🧩 JSON", "f:json"), ("📜 JSONL", "f:jsonl"), ("⚙️ YAML", "f:yaml")],
               [("📊 CSV", "f:csv"), ("📗 Excel", "f:xlsx"), ("📄 TXT", "f:txt")],
               [("🗃 SQLite", "f:sqlite"), ("🌐 HTML report", "f:html")],
               [("↔️ TSV", "f:tsv"), ("🏷 XML", "f:xml"), ("📝 Markdown", "f:md")],
               [("🧮 SQL", "f:sql"), ("📦 Parquet", "f:parquet")], BACK)
MERGES = menu([("🧩 One JSON", "g:json"), ("📄 One TXT", "g:txt")],
              [("📊 One CSV", "g:csv"), ("📗 One Excel", "g:xlsx")],
              [("📕 One PDF (PDFs + images)", "g:pdf")],
              [("🔗 Merge dataset (for export/database)", "merge")], BACK)
DATABASES = menu([("🍃 MongoDB", "d:mongo"), ("🐘 PostgreSQL", "d:postgres")],
                 [("🔥 Firestore", "d:firestore"), ("⚡ Realtime DB", "d:rtdb")], BACK)

def reset(s, stage="collect"):
    history = s.get("history", [])
    s.clear()
    s["history"] = history
    s.update(stage=stage, files=[], parsed={}, passwords=[], pos=0, manifest=[], undo=[])

async def start(u: Update, c: ContextTypes.DEFAULT_TYPE):
    if u.effective_user.id not in ALLOWED:
        return await u.message.reply_text(f"⛔ Private bot. Your ID: {u.effective_user.id}")
    reset(c.user_data)
    await u.message.reply_text(
        features.card("𝐕𝚨𝐌𝚸𝚰𝐑𝚬 · FILE VAULT",
                      "📤 Upload up to 200 files\n🗜 Archives · 🔐 Locked files\n"
                      f"🔄 Convert · 🔗 Merge · 🗄 Database\n{features.LINE}\nThen tap ✅ Done."),
        reply_markup=COLLECT)

async def document(u: Update, c):
    s = c.user_data
    if u.effective_user.id not in ALLOWED:
        return
    d = u.message.effective_attachment
    if isinstance(d, (list, tuple)):
        d = d[-1]  # largest photo size
    if s.get("stage") == "key" and u.message.document:
        raw = bytes(await (await d.get_file()).download_as_bytearray())
        await u.message.delete()
        try:
            s["key"] = json.loads(raw)
        except ValueError:
            return await u.effective_chat.send_message("❌ Not valid JSON. Send the service account file again.")
        if s["db"] == "rtdb":
            s["stage"] = "url"
            return await u.effective_chat.send_message("🔗 Now send the database URL.")
        return await push(u, c)
    if s.get("stage") != "collect":
        return await u.message.reply_text("Send /start to begin a new batch.")
    if len(s["files"]) >= MAX_FILES:
        return await u.message.reply_text("⚠️ 200 file limit reached. Tap Done.")
    if d.file_size > MAX_SIZE:
        return await u.message.reply_text(f"⚠️ {getattr(d, 'file_name', None) or 'File'}: over {MAX_MB} MB, skipped.")
    ext = ("jpg" if u.message.photo else "ogg" if u.message.voice else
           "mp3" if u.message.audio else "mp4")
    s["files"].append((getattr(d, "file_name", None) or f"{d.file_unique_id}.{ext}", d.file_id))
    n = len(s["files"])
    if n == 1 or n % 10 == 0 or n == MAX_FILES:
        await u.message.reply_text(f"📥 {n} file(s) received…", reply_markup=COLLECT)

async def process(u, c):
    s, chat = c.user_data, u.effective_chat
    s["stage"] = "busy"
    status = await chat.send_message("⚙️ Processing…")
    while s["pos"] < len(s["files"]):
        name, fid = s["files"][s["pos"]]
        try:
            raw = bytes(await (await c.bot.get_file(fid)).download_as_bytearray())
            s["manifest"] = [m for m in s["manifest"] if m[0] != f"{s['pos'] + 1}_{name}"]
            s["manifest"].append((f"{s['pos'] + 1}_{name}", len(raw), hashlib.sha256(raw).hexdigest()))
            result = await asyncio.to_thread(converter.parse, name, raw, s["passwords"])
            for k, v in result.items():
                s["parsed"][f"{s['pos'] + 1}_{k}"] = v
        except converter.Locked as e:
            s["stage"] = "password"
            return await chat.send_message(f"🔒 Locked: {e}\nSend the password, or /skip.")
        except Exception as e:
            await chat.send_message(f"⚠️ {name}: {type(e).__name__}, skipped.")
        s["pos"] += 1
        if s["pos"] % 5 == 0 and s["pos"] < len(s["files"]):
            await status.edit_text(f"⚙️ Processing\n{features.bar(s['pos'], len(s['files']))}")
    s["stage"] = "ready"
    await status.edit_text(features.home(s["parsed"]), reply_markup=FORMATS)

async def push(u, c):
    s, chat = c.user_data, u.effective_chat
    s["stage"] = "busy"
    await chat.send_message("🚀 Uploading to database…")
    try:
        n = await asyncio.to_thread(database.upload, s["db"], s["parsed"], s.get("url"), s.get("key"))
        s["history"].append(f"🗄 {n} records → {s['db']}")
        await chat.send_message(f"✅ Done. {n} records uploaded.", reply_markup=FORMATS)
    except Exception as e:  # error text may contain credentials, so show only the type
        await chat.send_message(f"❌ Upload failed ({type(e).__name__}). Some records may be in already.",
                                reply_markup=FORMATS)
    s.pop("url", None)
    s.pop("key", None)
    s["stage"] = "ready"

async def text(u: Update, c):
    s = c.user_data
    if u.effective_user.id not in ALLOWED:
        return
    stage, value = s.get("stage"), u.message.text.strip()
    if stage == "search":
        s["stage"] = "ready"
        hits = features.search(s["parsed"], value)
        if not hits:
            return await u.message.reply_text("🔍 No matches.", reply_markup=FORMATS)
        blob = json.dumps(hits, ensure_ascii=False, indent=2).encode()
        return await u.message.reply_document(io.BytesIO(blob), filename="search_results.json",
                                              caption=f"🔍 {len(hits)} match(es)", reply_markup=FORMATS)
    if stage not in ("password", "url"):
        return await u.message.reply_text("Send /start to begin.")
    await u.message.delete()  # keep secrets out of chat history
    if stage == "password":
        s["passwords"].append(value)
        return await process(u, c)
    s["url"] = value
    await push(u, c)

async def skip(u: Update, c):
    if u.effective_user.id in ALLOWED and c.user_data.get("stage") == "password":
        c.user_data["pos"] += 1
        await process(u, c)

async def button(u: Update, c):
    q, s = u.callback_query, c.user_data
    await q.answer()
    if u.effective_user.id not in ALLOWED:
        return
    chat, data = u.effective_chat, q.data
    if data == "reset":
        reset(s)
        return await chat.send_message("🔄 Cleared. Upload new files.", reply_markup=COLLECT)
    if data == "done" and s.get("stage") == "collect" and s["files"]:
        return await process(u, c)
    if s.get("stage") == "search" and data == "home":
        s["stage"] = "ready"
    if s.get("stage") in ("url", "key") and data == "home":
        s["stage"] = "ready"
    if s.get("stage") != "ready":
        return

    async def show(text, keys=FORMATS):  # edit the panel in place
        try:
            await q.edit_message_text(text[:4000], reply_markup=keys)
        except Exception:
            await chat.send_message(text[:4000], reply_markup=keys)

    if data == "home":
        await show(features.home(s["parsed"]))
    elif data == "m:export":
        await show("📤 Choose an output format:", EXPORTS)
    elif data == "m:merge":
        await show("🔗 Merge everything into:", MERGES)
    elif data.startswith("g:"):
        fmt = data[2:]
        s["stage"] = "busy"
        try:
            await show("⚙️ Merging…", None)
            if fmt == "pdf":  # uses the original uploads, not cleaned data
                originals = []
                for name, fid in s["files"]:
                    if name.lower().endswith((".pdf", ".jpg", ".jpeg", ".png", ".webp")):
                        f = await c.bot.get_file(fid)
                        originals.append((name, bytes(await f.download_as_bytearray())))
                blob = await asyncio.to_thread(merger.pdf, originals, s["passwords"])
            else:
                blob = await asyncio.to_thread(merger.single, s["parsed"], fmt)
            await chat.send_document(io.BytesIO(blob), filename=f"merged.{fmt}", reply_markup=FORMATS)
            s["history"].append(f"🔗 Merged into {fmt}")
        except Exception as e:
            await chat.send_message(f"❌ Merge failed: {type(e).__name__}", reply_markup=FORMATS)
        s["stage"] = "ready"
    elif data == "close":
        await show("👋 Panel closed. Send /menu to reopen.", None)
    elif data == "schema":
        await show(features.card("FIELDS", features.schema(s["parsed"])))
    elif data == "split":
        blob = await asyncio.to_thread(features.split, s["parsed"])
        await chat.send_document(io.BytesIO(blob), filename="split_parts.zip", reply_markup=FORMATS)
    elif data == "zip":
        s["stage"] = "busy"
        try:
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                for i, (name, fid) in enumerate(s["files"], 1):
                    f = await c.bot.get_file(fid)
                    z.writestr(f"{i:04d}_{name.replace('/', '_')}", bytes(await f.download_as_bytearray()))
            await chat.send_document(io.BytesIO(out.getvalue()), filename="originals.zip", reply_markup=FORMATS)
        except Exception as e:
            await chat.send_message(f"❌ ZIP failed: {type(e).__name__}", reply_markup=FORMATS)
        s["stage"] = "ready"
    elif data == "stats":
        await show("📊 DASHBOARD\n━━━━━━━━━━━━━━\n" + features.stats(s["parsed"]))
    elif data.startswith("files:"):
        names, page = list(s["parsed"]), int(data[6:])
        nav = []
        if page > 0:
            nav.append(("◀️ Prev", f"files:{page - 1}"))
        if (page + 1) * 15 < len(names):
            nav.append(("Next ▶️", f"files:{page + 1}"))
        lines = [f"• {n[:80]} ({len(s['parsed'][n])})" for n in names[page * 15:(page + 1) * 15]]
        await show("📁 FILES\n" + "\n".join(lines), menu(*([nav] if nav else []), BACK))
    elif data == "preview":
        lines = [f"▸ {n[:60]}\n{features.j(r[:2])[:250]}" for n, r in list(s["parsed"].items())[:5]]
        await show("👁 PREVIEW\n\n" + "\n\n".join(lines))
    elif data == "search":
        s["stage"] = "search"
        await show("🔍 Send a word to search for.", menu(BACK))
    elif data == "clean":
        s["undo"] = [*s["undo"][-4:], s["parsed"]]
        s["parsed"], n = features.clean(s["parsed"])
        await show(f"🧼 Removed {n} empty record(s).")
    elif data == "undo":
        if s["undo"]:
            s["parsed"] = s["undo"].pop()
            await show("↩️ Last change undone.")
        else:
            await show("Nothing to undo.")
    elif data == "sums":
        await chat.send_document(io.BytesIO(features.checksums(s["manifest"])),
                                 filename="checksums.csv", reply_markup=FORMATS)
    elif data == "dedupe":
        s["undo"] = [*s["undo"][-4:], s["parsed"]]
        s["parsed"], n = features.dedupe(s["parsed"])
        await show(f"🧹 Removed {n} duplicate record(s).")
    elif data == "merge":
        s["undo"] = [*s["undo"][-4:], s["parsed"]]
        s["parsed"] = features.merge(s["parsed"])
        await show("🔗 All records merged into one dataset.")
    elif data == "history":
        await show("🕘 HISTORY\n" + ("\n".join(s["history"][-15:]) or "Nothing yet."))
    elif data.startswith("f:"):
        fmt = data[2:]
        s["stage"] = "busy"
        try:
            blob, filename = await asyncio.to_thread(features.export, s["parsed"], fmt)
            await chat.send_document(io.BytesIO(blob), filename=filename, reply_markup=FORMATS)
            s["history"].append(f"📤 Exported {fmt}")
        except Exception as e:
            await chat.send_message(f"❌ Export failed: {type(e).__name__}", reply_markup=FORMATS)
        s["stage"] = "ready"
    elif data == "dbmenu":
        await chat.send_message("🗄 Choose your database:", reply_markup=DATABASES)
    elif data.startswith("d:"):
        s["db"] = data[2:]
        if s["db"] in ("mongo", "postgres"):
            s["stage"] = "url"
            await chat.send_message("🔗 Send the connection URL. I delete it from chat after reading.")
        else:
            s["stage"] = "key"
            await chat.send_message("🔑 Upload your Firebase service account .json file.")

async def help_cmd(u: Update, c):
    await u.message.reply_text(features.card("GUIDE",
        "/start  new batch\n/menu   open panel\n/skip   skip locked file\n/help   this guide\n\n"
        "Upload files, tap Done, then use the panel."))

async def menu_cmd(u: Update, c):
    s = c.user_data
    if u.effective_user.id in ALLOWED and s.get("stage") == "ready":
        return await u.message.reply_text(features.home(s["parsed"]), reply_markup=FORMATS)
    await u.message.reply_text("Upload files and tap Done first. /start begins a new batch.")

async def setup(app):
    await app.bot.set_my_commands([("start", "New batch"), ("menu", "Open panel"),
                                   ("skip", "Skip locked file"), ("help", "Guide")])

builder = Application.builder().token(os.environ["BOT_TOKEN"]).post_init(setup)
if API:
    builder = (builder.base_url(f"{API}/bot").base_file_url(f"{API}/file/bot").local_mode(True)
               .read_timeout(600).write_timeout(600).media_write_timeout(600))
app = builder.build()
app.add_handler(CommandHandler("help", help_cmd))
app.add_handler(CommandHandler("menu", menu_cmd))
app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("skip", skip))
app.add_handler(CallbackQueryHandler(button))
app.add_handler(MessageHandler(filters.Document.ALL | filters.PHOTO | filters.VIDEO | filters.AUDIO
                               | filters.VOICE | filters.VIDEO_NOTE | filters.ANIMATION, document))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text))
app.run_polling()
