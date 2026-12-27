"""Turn any file into a list of JSON records; export records to other formats."""
import base64, csv, io, json, os, zipfile
import msoffcrypto, pandas as pd, pyzipper, xmltodict, yaml
from docx import Document
from pypdf import PdfReader
import archives, formats

MAX_UNZIP, MAX_ENTRIES, CHUNK = int(os.getenv("MAX_UNZIP_MB", "200")) * 1024 * 1024, 1000, 500_000
TEXT = {"txt", "log", "md", "py", "js", "html", "css", "ini", "cfg", "sql"}

class Locked(Exception):
    pass

def decode(b):
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("latin-1")

def rows(obj):
    items = obj if isinstance(obj, list) else [obj]
    return [x if isinstance(x, dict) else {"value": x} for x in items]

def binary(data):
    return [{"part": i // CHUNK, "base64": base64.b64encode(data[i:i + CHUNK]).decode()}
            for i in range(0, max(len(data), 1), CHUNK)]

def unlock_office(name, data, passwords):
    try:
        locked = msoffcrypto.OfficeFile(io.BytesIO(data)).is_encrypted()
    except Exception:
        return data
    if not locked:
        return data
    for pw in passwords:
        try:
            f, out = msoffcrypto.OfficeFile(io.BytesIO(data)), io.BytesIO()
            f.load_key(password=pw)
            f.decrypt(out)
            return out.getvalue()
        except Exception:
            pass
    raise Locked(name)

def unzip(name, data, passwords, depth, budget):
    result = {}
    with pyzipper.AESZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            budget[0] -= info.file_size
            budget[1] -= 1
            if min(budget) < 0:
                raise ValueError("ZIP is too large or has too many files")
            inner = f"{name}/{info.filename}"
            if info.flag_bits & 1:
                for pw in passwords:
                    try:
                        blob = z.read(info, pwd=pw.encode())
                        break
                    except Exception:
                        pass
                else:
                    raise Locked(inner)
            else:
                blob = z.read(info)
            result.update(parse(inner, blob, passwords, depth + 1, budget))
    return result

def parse(name, data, passwords=(), depth=0, budget=None):
    """Return {filename: [records]}."""
    budget = budget if budget is not None else [MAX_UNZIP, MAX_ENTRIES]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext == "zip" and depth < 3 and zipfile.is_zipfile(io.BytesIO(data)):
        return unzip(name, data, passwords, depth, budget)
    if ext in {"rar", "7z"} and depth < 3:
        read = archives.read_rar if ext == "rar" else archives.read_7z
        try:
            members = read(data, passwords, budget)
        except archives.BadPassword:
            raise Locked(name)
        result = {}
        for inner, blob in members:
            result.update(parse(f"{name}/{inner}", blob, passwords, depth + 1, budget))
        return result
    if ext in formats.COMPRESSED and depth < 3:
        result = {}
        for inner, size, read in formats.members(name, ext, data, budget[0]):
            archives.charge(budget, size)
            result.update(parse(f"{name}/{inner}", read(), passwords, depth + 1, budget))
        return result
    if ext in {"docx", "xlsx", "pptx", "xls", "doc"}:
        data = unlock_office(name, data, passwords)
    pdf = None
    if ext == "pdf":
        pdf = PdfReader(io.BytesIO(data))
        if pdf.is_encrypted and not any(pdf.decrypt(p) for p in ["", *passwords]):
            raise Locked(name)
    try:
        if pdf:
            r = [{"page": i + 1, "text": p.extract_text()} for i, p in enumerate(pdf.pages)]
        elif ext in formats.PARSERS:
            r = formats.PARSERS[ext](data)
        elif ext in {"jpg", "jpeg", "png", "gif", "webp", "bmp", "tiff"}:
            r = formats.p_image(data) + binary(data)
        elif ext == "json":
            r = rows(json.loads(decode(data)))
        elif ext == "jsonl":
            r = rows([json.loads(x) for x in decode(data).splitlines() if x.strip()])
        elif ext in {"csv", "tsv"}:
            r = list(csv.DictReader(io.StringIO(decode(data)), delimiter="\t" if ext == "tsv" else ","))
        elif ext in {"xlsx", "xls"}:
            sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=str)
            r = [{"sheet": s, **row} for s, df in sheets.items()
                 for row in df.fillna("").to_dict("records")]
        elif ext == "docx":
            r = [{"paragraph": i + 1, "text": p.text}
                 for i, p in enumerate(Document(io.BytesIO(data)).paragraphs) if p.text]
        elif ext == "xml":
            r = rows(xmltodict.parse(data))
        elif ext in {"yml", "yaml"}:
            r = rows(yaml.safe_load(decode(data)))
        elif ext in TEXT:
            r = [{"line": i + 1, "text": t} for i, t in enumerate(decode(data).splitlines())]
        else:
            r = binary(data)
    except Exception:
        r = binary(data)  # broken or unusual file: keep the raw bytes
    return {name: json.loads(json.dumps(r, default=str))}

def export(parsed, fmt):
    """Return a ZIP (bytes) holding every file converted to fmt."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for i, (name, recs) in enumerate(parsed.items(), 1):
            if fmt == "json":
                blob = json.dumps(recs, ensure_ascii=False, indent=2)
            elif fmt == "txt":
                blob = "\n".join(str(r.get("text", json.dumps(r, ensure_ascii=False))) for r in recs)
            else:
                df = pd.json_normalize(recs)
                if fmt == "csv":
                    blob = df.to_csv(index=False)
                else:
                    buf = io.BytesIO()
                    df.head(1_000_000).astype(str).to_excel(buf, index=False)
                    blob = buf.getvalue()
            z.writestr(f"{i:04d}_{name.replace('/', '_').replace(chr(92), '_')}.{fmt}", blob)
    return out.getvalue()
