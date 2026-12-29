"""Importación de la "Nómina de Personas Jurídicas y Empresas" publicada por el SII.

El SII publica este archivo (.txt) en https://www.sii.cl/sobre_el_sii/nominapersonasjuridicas.html con
RUT, razón social, tramo de ventas, número de trabajadores, región, comuna, rubro y actividad económica.
No existe una API pública: la institución descarga el archivo y lo carga en la plataforma.

El cruce con empresas ya identificadas se hace por RUT o por razón social normalizada dentro de la misma
comuna. Las coincidencias aproximadas quedan marcadas como "pendiente de verificación".
"""
import csv
import io
import re
from collections.abc import Iterator
from difflib import SequenceMatcher

from app.services.taxonomy import normalize, size_from_sii_tramo

SOURCE_URL = "https://www.sii.cl/sobre_el_sii/nominapersonasjuridicas.html"

LEGAL_SUFFIXES = r"\b(s\.?\s?p\.?\s?a|spa|ltda|limitada|s\.?\s?a|eirl|e\.i\.r\.l|sociedad anonima|y cia|cia|" \
                 r"sociedad|comercial|inversiones|servicios)\b\.?"

COLUMN_ALIASES = {
    "rut": ["rut"], "dv": ["dv", "digito verificador"],
    "razon_social": ["razon social", "nombre o razon social", "nombre"],
    "tramo": ["tramo segun ventas", "tramo ventas", "tramo de ventas", "tramo"],
    "trabajadores": ["numero de trabajadores dependientes informados", "numero de trabajadores", "trabajadores"],
    "comuna": ["comuna"], "region": ["region"],
    "actividad": ["actividad economica", "glosa actividad", "actividad"],
    "codigo_actividad": ["codigo actividad", "cod actividad"],
    "rubro": ["rubro economico", "rubro"], "subrubro": ["subrubro economico", "subrubro"],
}


def name_key(name: str) -> str:
    n = normalize(name)
    n = re.sub(LEGAL_SUFFIXES, " ", n)
    n = re.sub(r"[^a-z0-9 ]", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def name_similarity(a: str, b: str) -> float:
    ka, kb = name_key(a), name_key(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    return SequenceMatcher(None, ka, kb).ratio()


def _map_header(headers: list[str]) -> dict[str, int]:
    norm = [normalize(h).replace("_", " ") for h in headers]
    mapping: dict[str, int] = {}
    for key, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            idx = next((i for i, h in enumerate(norm) if h == alias), None)
            if idx is None:
                idx = next((i for i, h in enumerate(norm) if alias in h and i not in mapping.values()), None)
            if idx is not None:
                mapping[key] = idx
                break
    return mapping


def iter_rows(content: bytes, filename: str) -> Iterator[dict]:
    if filename.lower().endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        rows = wb.active.iter_rows(values_only=True)
        headers = [str(h or "") for h in next(rows)]
        rows_iter = ([("" if c is None else str(c)) for c in r] for r in rows)
    else:
        text = content.decode("utf-8", errors="ignore")
        if text.count("�") > 10 or "Ã" in text[:2000]:
            text = content.decode("latin-1")
        sample = text[:5000]
        delim = "\t" if sample.count("\t") > sample.count(";") else (";" if sample.count(";") > sample.count(",") else ",")
        reader = csv.reader(io.StringIO(text), delimiter=delim)
        headers = next(reader)
        rows_iter = reader
    mapping = _map_header(headers)
    if "razon_social" not in mapping:
        raise ValueError("No se encontró la columna de razón social. Columnas detectadas: " + ", ".join(headers[:20]))
    for r in rows_iter:
        row = {k: (r[i].strip() if i < len(r) and r[i] is not None else "") for k, i in mapping.items()}
        if row.get("razon_social"):
            if row.get("rut") and row.get("dv"):
                row["rut"] = f"{row['rut']}-{row['dv']}"
            row["size"] = size_from_sii_tramo(row.get("tramo"))
            yield row
