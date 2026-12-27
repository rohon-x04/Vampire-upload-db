"""Upload records to MongoDB, Firestore, Firebase Realtime DB or PostgreSQL."""
import json, uuid
import firebase_admin, psycopg
from firebase_admin import credentials, db, firestore
from pymongo import MongoClient

def batches(x, n=400):
    for i in range(0, len(x), n):
        yield x[i:i + n]

def upload(kind, parsed, url=None, key=None):
    docs = [{"file": f, "index": i, "data": r}
            for f, recs in parsed.items() for i, r in enumerate(recs)]
    if not docs:
        return 0
    if kind == "mongo":
        with MongoClient(url, serverSelectionTimeoutMS=10000) as client:
            col = client.get_default_database("telegram_bot")["uploads"]
            for b in batches(docs):
                col.insert_many([dict(d) for d in b])
    elif kind == "postgres":
        with psycopg.connect(url, connect_timeout=10) as con:
            con.execute("CREATE TABLE IF NOT EXISTS uploads (id bigserial PRIMARY KEY, file text, idx int, data jsonb)")
            con.cursor().executemany(
                "INSERT INTO uploads (file, idx, data) VALUES (%s, %s, %s)",
                [(d["file"], d["index"], json.dumps(d["data"])) for d in docs])
    else:
        app = firebase_admin.initialize_app(
            credentials.Certificate(key), {"databaseURL": url} if url else None, name=uuid.uuid4().hex)
        try:
            if kind == "firestore":
                client = firestore.client(app)
                for b in batches(docs, 8):  # small batches stay under the request size limit
                    w = client.batch()
                    for d in b:
                        w.set(client.collection("uploads").document(), d)
                    w.commit()
            else:  # Realtime DB; whole record stored as a string to avoid illegal key names
                ref = db.reference("uploads", app=app)
                for d in docs:
                    ref.push({**d, "data": json.dumps(d["data"])})
        finally:
            firebase_admin.delete_app(app)
    return len(docs)
