"""Combine many uploads into one downloadable file."""
import io, json
import pandas as pd
from PIL import Image
from pypdf import PdfReader, PdfWriter

def single(parsed, fmt):
    rows = [{"source_file": n, **r} for n, recs in parsed.items() for r in recs]
    if fmt == "json":
        return json.dumps(rows, ensure_ascii=False, indent=2).encode()
    if fmt == "txt":
        return "\n\n".join(
            f"===== {n} =====\n" + "\n".join(str(r.get("text", json.dumps(r, ensure_ascii=False))) for r in recs)
            for n, recs in parsed.items()).encode()
    df = pd.json_normalize(rows)
    if fmt == "csv":
        return df.to_csv(index=False).encode()
    if len(df) > 1_048_575:
        raise ValueError("Too many rows for Excel")
    buf = io.BytesIO()
    df.astype(str).to_excel(buf, index=False)
    return buf.getvalue()

def pdf(files, passwords=()):
    """files: [(name, bytes)] of PDFs and images, merged in upload order."""
    writer = PdfWriter()
    for name, data in files:
        if name.lower().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted and not any(reader.decrypt(p) for p in ["", *passwords]):
                continue
        else:
            page = io.BytesIO()
            Image.open(io.BytesIO(data)).convert("RGB").save(page, "PDF")
            reader = PdfReader(page)
        for p in reader.pages:
            writer.add_page(p)
    if not writer.pages:
        raise ValueError("No pages")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
