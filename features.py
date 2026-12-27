"""Data tools and extra export formats."""
import html, io, json, sqlite3, tempfile, zipfile, os
from collections import Counter
import pandas as pd, yaml
import converter, formats

def j(x):
    return json.dumps(x, ensure_ascii=False)

def bar(done, total, width=12):
    n = round(width * done / max(total, 1))
    return "▰" * n + "▱" * (width - n) + f" {100 * done // max(total, 1)}%"

def stats(parsed):
    types = Counter(n.rsplit(".", 1)[-1].lower()[:8] if "." in n else "other" for n in parsed)
    total = sum(map(len, parsed.values()))
    return (f"📁 Files: {len(parsed)}\n🧾 Records: {total}\n"
            + "\n".join(f"• {t}: {c}" for t, c in types.most_common(10)))

def dedupe(parsed):
    seen, removed, out = set(), 0, {}
    for name, recs in parsed.items():
        out[name] = []
        for r in recs:
            key = json.dumps(r, sort_keys=True)
            if "base64" not in r and key in seen:
                removed += 1
                continue
            seen.add(key)
            out[name].append(r)
    return out, removed

def search(parsed, word):
    w = word.lower()
    return [{"file": n, "data": r} for n, recs in parsed.items() for r in recs
            if "base64" not in r and w in j(r).lower()]

def clean(parsed):
    empty = lambda r: all(str(v).strip() in ("", "None") for k, v in r.items()
                          if k not in ("line", "page", "paragraph", "slide", "sheet"))
    out = {n: [r for r in recs if not empty(r)] for n, recs in parsed.items()}
    return out, sum(map(len, parsed.values())) - sum(map(len, out.values()))

def checksums(manifest):
    seen, rows = {}, ["file,bytes,sha256,same_as"]
    for name, size, digest in manifest:
        safe = '"' + name.replace('"', "'") + '"'
        rows.append(f"{safe},{size},{digest},{seen.get(digest, '')}")
        seen.setdefault(digest, safe)
    return "\n".join(rows).encode()

def merge(parsed):
    return {"merged": [{"source_file": n, **r} for n, recs in parsed.items() for r in recs]}

def export(parsed, fmt):
    """Return (bytes, filename)."""
    if fmt in ("json", "csv", "xlsx", "txt"):
        return converter.export(parsed, fmt), f"converted_{fmt}.zip"
    if fmt == "sqlite":
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "data.db")
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE records (file TEXT, idx INTEGER, data TEXT)")
            con.executemany("INSERT INTO records VALUES (?,?,?)",
                            ((n, i, j(r)) for n, recs in parsed.items() for i, r in enumerate(recs)))
            con.commit()
            con.close()
            with open(path, "rb") as f:
                return f.read(), "data.db"
    if fmt == "html":
        body = "".join(f"<h2>{html.escape(n)} ({len(r)})</h2><pre>{html.escape(j(r[:20]))}</pre>"
                       for n, r in parsed.items())
        page = ("<meta charset='utf-8'><style>body{font-family:sans-serif;max-width:900px;margin:auto;"
                "padding:16px}pre{white-space:pre-wrap;word-break:break-all}</style>"
                f"<h1>File report</h1>{body}")
        return page.encode(), "report.html"
    if fmt in formats.OUTPUTS:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for i, (n, recs) in enumerate(parsed.items(), 1):
                z.writestr(f"{i:04d}_{n.replace('/', '_')}.{fmt}", formats.render(recs, fmt))
        return out.getvalue(), f"converted_{fmt}.zip"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for i, (n, recs) in enumerate(parsed.items(), 1):
            text = ("\n".join(map(j, recs)) if fmt == "jsonl"
                    else yaml.safe_dump(recs, allow_unicode=True))
            z.writestr(f"{i:04d}_{n.replace('/', '_')}.{fmt}", text)
    return out.getvalue(), f"converted_{fmt}.zip"
