"""Extra input parsers, compressed files, and output formats."""
import bz2, csv, email, gzip, io, json, lzma, os, re, sqlite3, tarfile, tempfile, tomllib
import zipfile
from email import policy
import pandas as pd, xmltodict
from bs4 import BeautifulSoup
from pptx import Presentation
from striprtf.striprtf import rtf_to_text
from PIL import Image

def text(b):
    return b.decode("utf-8-sig", "replace")

def lines(s):
    return [{"line": i + 1, "text": t} for i, t in enumerate(s.splitlines()) if t.strip()]

def soup_text(b):
    return BeautifulSoup(b, "html.parser").get_text("\n")

def p_pptx(b):
    return [{"slide": i, "text": "\n".join(s.text for s in sl.shapes if s.has_text_frame)}
            for i, sl in enumerate(Presentation(io.BytesIO(b)).slides, 1)]

def p_odf(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        if z.getinfo("content.xml").file_size > 50_000_000:
            raise ValueError("too large")
        return lines(BeautifulSoup(z.read("content.xml"), "xml").get_text("\n"))

def p_epub(b):
    out, total = [], 0
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for i in z.infolist():
            if i.filename.lower().endswith((".xhtml", ".html", ".htm")):
                total += i.file_size
                if total > 50_000_000:
                    raise ValueError("too large")
                out.append({"chapter": i.filename, "text": soup_text(z.read(i))})
    return out

def p_eml(b):
    m = email.message_from_bytes(b, policy=policy.default)
    body = m.get_body(("plain", "html"))
    return [{**{k.lower(): str(v) for k, v in m.items() if k in ("From", "To", "Subject", "Date")},
             "body": body.get_content() if body else ""}]

def p_cards(b):  # vcf and ics
    out, cur = [], None
    for line in re.sub(r"\r?\n[ \t]", "", text(b)).splitlines():
        key, _, val = line.partition(":")
        if key == "BEGIN" and val in ("VCARD", "VEVENT"):
            cur = {}
        elif key == "END" and val in ("VCARD", "VEVENT") and cur is not None:
            out.append(cur)
            cur = None
        elif cur is not None and val:
            cur[key.split(";")[0].lower()] = val
    return out

def p_subs(b):
    out = []
    for block in re.split(r"\n\s*\n", text(b).replace("\r", "")):
        ls = block.split("\n")
        for i, line in enumerate(ls):
            if "-->" in line:
                start, end = line.split("-->", 1)
                out.append({"start": start.strip(), "end": end.strip(), "text": " ".join(ls[i + 1:])})
                break
    return out

def p_sqlite(b):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "in.db")
        with open(path, "wb") as f:
            f.write(b)
        con = sqlite3.connect(path)
        con.row_factory = sqlite3.Row
        try:
            names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            quoted = [(n, '"' + n.replace('"', '""') + '"') for n in names]
            return [{"table": n, **dict(r)} for n, q in quoted
                    for r in con.execute(f"SELECT * FROM {q} LIMIT 100000")]
        finally:
            con.close()

def p_image(b):
    im = Image.open(io.BytesIO(b))
    return [{"format": im.format, "width": im.width, "height": im.height, "mode": im.mode}]

PARSERS = {
    "pptx": p_pptx, "odt": p_odf, "ods": p_odf, "odp": p_odf, "epub": p_epub, "eml": p_eml,
    "vcf": p_cards, "ics": p_cards, "srt": p_subs, "vtt": p_subs,
    "db": p_sqlite, "sqlite": p_sqlite, "sqlite3": p_sqlite,
    "html": lambda b: lines(soup_text(b)), "htm": lambda b: lines(soup_text(b)),
    "rtf": lambda b: lines(rtf_to_text(text(b), errors="ignore")),
    "toml": lambda b: [tomllib.loads(text(b))],
    "parquet": lambda b: pd.read_parquet(io.BytesIO(b)).to_dict("records"),
}
COMPRESSED = {"tar", "tgz", "gz", "bz2", "xz"}

def members(name, ext, data, limit):
    """Yield (name, bytes) from tar/gz/bz2/xz without writing to disk."""
    if ext in ("tar", "tgz"):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as t:
            for m in t:
                if m.isfile():
                    yield m.name, m.size, lambda m=m: t.extractfile(m).read()
    else:
        opener = {"gz": gzip, "bz2": bz2, "xz": lzma}[ext]
        with opener.open(io.BytesIO(data)) as f:
            blob = f.read(limit + 1)
        yield name.rsplit("/", 1)[-1][:-len(ext) - 1], len(blob), lambda: blob

OUTPUTS = {"tsv", "xml", "md", "sql", "parquet"}

def render(recs, fmt):
    if fmt == "xml":
        return xmltodict.unparse({"records": {"record": [{"data": json.dumps(r, ensure_ascii=False)}
                                                         for r in recs]}}, pretty=True)
    if fmt == "sql":
        rows = ",\n".join("('" + json.dumps(r, ensure_ascii=False).replace("'", "''") + "')" for r in recs)
        return "CREATE TABLE records (data TEXT);\n" + (f"INSERT INTO records VALUES\n{rows};\n" if rows else "")
    df = pd.json_normalize(recs)
    if fmt == "tsv":
        return df.to_csv(index=False, sep="\t")
    if fmt == "md":
        return df.to_markdown(index=False)
    buf = io.BytesIO()
    df.astype(str).to_parquet(buf, index=False)
    return buf.getvalue()
