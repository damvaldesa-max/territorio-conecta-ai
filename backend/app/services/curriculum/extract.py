"""Extracción de texto de documentos institucionales (PDF, DOCX, XLSX, CSV)."""
import csv
import io
from dataclasses import dataclass, field

ALLOWED = {".pdf": "application/pdf",
           ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
           ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           ".csv": "text/csv"}


@dataclass
class Extracted:
    text: str
    pages: list[str] = field(default_factory=list)  # texto por página (PDF) o por hoja/sección
    tables: list[list[list[str]]] = field(default_factory=list)  # tablas (XLSX/CSV/DOCX)
    warnings: list[str] = field(default_factory=list)


def extract(content: bytes, filename: str) -> Extracted:
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED:
        raise ValueError(f"Formato no soportado: {ext or 'sin extensión'}. Use PDF, DOCX, XLSX o CSV.")
    return {".pdf": _pdf, ".docx": _docx, ".xlsx": _xlsx, ".csv": _csv}[ext](content)


def _pdf(content: bytes) -> Extracted:
    import fitz  # PyMuPDF

    doc = fitz.open(stream=content, filetype="pdf")
    pages = [p.get_text("text") for p in doc]
    warnings = []
    if sum(len(p.strip()) for p in pages) < 50 * max(len(pages), 1) * 0.2:
        warnings.append("El PDF contiene poco texto seleccionable; podría ser un documento escaneado "
                        "(requiere OCR, no incluido en el MVP).")
    return Extracted("\n\n".join(pages), pages, [], warnings)


def _docx(content: bytes) -> Extracted:
    import docx

    d = docx.Document(io.BytesIO(content))
    parts = [p.text for p in d.paragraphs]
    tables = []
    for t in d.tables:
        rows = [[c.text.strip() for c in r.cells] for r in t.rows]
        tables.append(rows)
        parts += ["\t".join(r) for r in rows]
    text = "\n".join(parts)
    return Extracted(text, [text], tables)


def _xlsx(content: bytes) -> Extracted:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    tables, pages = [], []
    for ws in wb.worksheets:
        rows = [["" if c is None else str(c).strip() for c in r] for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(r)]
        if rows:
            tables.append(rows)
            pages.append(f"[Hoja: {ws.title}]\n" + "\n".join("\t".join(r) for r in rows))
    return Extracted("\n\n".join(pages), pages, tables)


def _csv(content: bytes) -> Extracted:
    text = content.decode("utf-8-sig", errors="ignore")
    if "�" in text:
        text = content.decode("latin-1")
    sample = text[:3000]
    delim = ";" if sample.count(";") > sample.count(",") else ("\t" if "\t" in sample else ",")
    rows = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text), delimiter=delim) if any(r)]
    return Extracted("\n".join("\t".join(r) for r in rows), [text], [rows])
