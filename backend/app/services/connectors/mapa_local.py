"""Búsqueda en el mapa local de Chile (OpenStreetMap + SII) construido por `python -m app.mapa_local`.

Consulta un archivo SQLite propio: sin claves, sin costo por búsqueda y sin depender de servidores públicos.
"""
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.services import geo
from app.services.connectors.base import CompanyCandidate, Connector, ConnectorResult
from app.services.connectors.sii import SOURCE_URL as SII_URL
from app.services.taxonomy import classify_sii, size_from_sii_tramo

NOT_BUILT = "Falta construir el mapa local de Chile: ejecute «Iniciar.command» o python -m app.mapa_local"
PRECISION_LABEL = {"exacta": "dirección exacta", "numeracion": "estimada por numeración de la calle",
                   "calle": "centro de la calle", None: "solo comuna"}


def db_path() -> Path:
    return get_settings().storage_dir / "mapa" / "mapa_local.db"


def available() -> bool:
    return db_path().is_file()


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db_path()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def meta() -> dict:
    if not available():
        return {}
    with closing(_connect()) as con:
        return dict(con.execute("SELECT clave, valor FROM meta").fetchall())


def _within(con, table: str, lat: float, lon: float, radius_m: float) -> list[tuple[float, sqlite3.Row]]:
    la1, lo1, la2, lo2 = geo.bbox(lat, lon, radius_m)
    rows = con.execute(f"SELECT * FROM {table} WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?", (la1, la2, lo1, lo2))
    hits = [(geo.haversine_m(lat, lon, r["lat"], r["lon"]), r) for r in rows]
    return sorted((h for h in hits if h[0] <= radius_m), key=lambda h: h[0])


def search_osm(lat: float, lon: float, radius_m: float) -> list[CompanyCandidate]:
    from app.services.connectors.osm import parse_overpass

    with closing(_connect()) as con:
        rows = _within(con, "osm", lat, lon, radius_m)
    out = []
    for _, r in rows:
        kind, oid = r["id"].split("/")
        cands = parse_overpass({"elements": [{"type": kind, "id": int(oid), "lat": r["lat"], "lon": r["lon"],
                                              "timestamp": r["ts"], "tags": json.loads(r["tags"])}]})
        for c in cands:
            c.comuna, c.region = r["comuna"] or c.comuna, r["region"] or c.region  # límite oficial en OSM
            out.append(c)
    return out


def _sii_candidate(r: sqlite3.Row) -> CompanyCandidate:
    size = size_from_sii_tramo(r["tramo"])
    date = datetime.fromisoformat(r["fecha"][:10]).replace(tzinfo=UTC) if r["fecha"] else None
    info = {"tipo_direccion": r["tipo"], "precision_ubicacion": r["precision"] or "comuna",
            "rubro_sii": r["rubro"], "subrubro_sii": r["subrubro"], "anio_comercial": r["anio"]}
    return CompanyCandidate(
        source="sii_nomina", external_id=r["id"], source_url=SII_URL, name=r["nombre"], legal_name=r["nombre"],
        rut=r["rut"], lat=r["lat"], lon=r["lon"], address=r["direccion"] or None, comuna=r["comuna"].title() or None,
        region=r["region"].title() or None, rubro=classify_sii(r["rubro"], r["subrubro"], r["actividad"]),
        activity=(r["actividad"] or "").capitalize()[:300] or None, size=size,
        size_source=None if size == "desconocido" else f"SII – año comercial {r['anio']}: tramo de ventas {r['tramo']}",
        workers=r["trabajadores"], source_updated_at=date,
        confidence={"exacta": 0.75, "numeracion": 0.7, "calle": 0.6}.get(r["precision"], 0.5),
        tags=info, raw={**info, "tramo": r["tramo"], "trabajadores": r["trabajadores"]})


def _n(x: int) -> str:
    return f"{x:,}".replace(",", ".")


class SiiMapConnector(Connector):
    name = "sii_nomina"
    label = "SII – personas jurídicas"
    description = ("Empresas formales con giro vigente: RUT, tramo de ventas, trabajadores y actividad, ubicadas por la "
                   "dirección que declararon. Datos del mapa local; no incluye personas naturales con giro.")
    docs_url = SII_URL
    not_configured_message = NOT_BUILT

    def is_configured(self) -> bool:
        return available()

    def search_area(self, lat, lon, radius_m):
        limit = get_settings().sii_max_results
        with closing(_connect()) as con:
            rows = _within(con, "sii", lat, lon, radius_m)
        active = [h for h in rows if h[1]["activa"]]
        idle = len(rows) - len(active)
        text = f"{_n(len(active))} empresas ubicadas en el radio"
        if len(active) > limit:
            # En zonas muy densas las más cercanas serían solo una cuadra: se prioriza el tamaño en todo el radio
            active.sort(key=lambda h: (-int(h[1]["tramo"] or 0), -(h[1]["trabajadores"] or 0), h[0]))
            active = active[:limit]
            text += f"; se muestran las {_n(limit)} de mayor tamaño. Reduzca el radio para verlas todas"
        if idle:
            text += f". Se omiten {_n(idle)} sin ventas ni trabajadores informados"
        return [_sii_candidate(r) for _, r in active], text

    def comuna(self, lat: float, lon: float) -> ConnectorResult | None:
        """Empresas de la comuna del centro cuya dirección no se pudo ubicar en el mapa."""
        if not available():
            return None
        limit = get_settings().sii_max_comuna
        with closing(_connect()) as con:
            near = next((h for r in (300, 3000, 15000) if (h := _within(con, "sii", lat, lon, r))), None)
            if not near:
                return None
            votes = [h[1]["comuna_key"] for h in near[:15]]
            key = max(set(votes), key=votes.count)
            where = "FROM sii WHERE comuna_key = ? AND lat IS NULL AND activa = 1"
            total = con.execute(f"SELECT count(*) {where}", (key,)).fetchone()[0]
            rows = con.execute(f"SELECT * {where} ORDER BY CAST(tramo AS INTEGER) DESC, trabajadores DESC, id LIMIT ?",
                               (key, limit)).fetchall()
        cands = [_sii_candidate(r) for r in rows]
        text = (f"{_n(total)} direcciones de empresas de {key.title()} que no se pudieron ubicar en el mapa: "
                "pueden estar dentro o fuera del radio")
        if total > limit:
            text += f". Se toman las {_n(limit)} de mayor tamaño y se agrupan las de un mismo RUT"
        return ConnectorResult("sii_comuna", "SII – solo comuna", "ok", text, cands)

