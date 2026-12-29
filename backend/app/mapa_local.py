"""Construye el mapa local de empresas de Chile. Uso:  python -m app.mapa_local

Combina dos fuentes públicas y gratuitas, sin claves ni servidores externos en cada búsqueda:
  1. OpenStreetMap (extracto de Chile de Geofabrik, ~350 MB): locales y organizaciones en el mapa,
     límites comunales, calles y numeraciones.
  2. SII (nóminas de personas jurídicas, ~150 MB): empresas formales, tamaño, trabajadores y
     direcciones (casa matriz y sucursales), ubicadas con la numeración de OpenStreetMap.

El resultado es storage/mapa/mapa_local.db (SQLite). Ejecutar de nuevo para actualizar los datos.
"""
import argparse
import csv
import io
import json
import logging
import os
import sqlite3
import sys
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.services.connectors.direcciones import Geocoder, comuna_key
from app.services.connectors.osm import is_organization
from app.services.taxonomy import normalize

log = logging.getLogger("mapa_local")

OSM_URL = "https://download.geofabrik.de/south-america/chile-latest.osm.pbf"
SII_BASE = "https://www.sii.cl/estadisticas/nominas/"
SII_DIRECCIONES = "PUB_NOM_DIRECCIONES.zip"

SCHEMA = """
CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE osm (id TEXT PRIMARY KEY, lat REAL, lon REAL, comuna TEXT, region TEXT, ts TEXT, tags TEXT);
CREATE TABLE sii (id TEXT PRIMARY KEY, rut TEXT, nombre TEXT, tipo TEXT, tramo TEXT, trabajadores INTEGER,
  rubro TEXT, subrubro TEXT, actividad TEXT, direccion TEXT, comuna TEXT, comuna_key TEXT, region TEXT,
  fecha TEXT, anio TEXT, activa INTEGER, lat REAL, lon REAL, precision TEXT);
"""


def db_path() -> Path:
    return get_settings().storage_dir / "mapa" / "mapa_local.db"


def download(url: str, dest: Path, attempts: int = 12) -> Path:
    """Descarga con reanudación: si el servidor corta, continúa desde lo ya recibido."""
    if dest.exists():
        print(f"  ya descargado: {dest.name}", flush=True)
        return dest
    tmp = dest.with_suffix(dest.suffix + ".parcial")
    etag_file = dest.with_suffix(dest.suffix + ".etag")
    stalled, shown = 0, -1
    while stalled < attempts:
        have = tmp.stat().st_size if tmp.exists() else 0
        headers = {"User-Agent": get_settings().http_user_agent, "Accept-Encoding": "identity"}
        if have and etag_file.exists():
            headers |= {"Range": f"bytes={have}-", "If-Range": etag_file.read_text()}
        try:
            with httpx.stream("GET", url, follow_redirects=True, timeout=60, headers=headers) as r:
                r.raise_for_status()
                resumed = r.status_code == 206
                done = have if resumed else 0
                total = done + int(r.headers.get("content-length", 0))
                tag = r.headers.get("etag") or r.headers.get("last-modified")
                if tag and not tag.startswith("W/"):
                    etag_file.write_text(tag)
                with tmp.open("ab" if resumed else "wb") as f:
                    for chunk in r.iter_bytes(1 << 18):
                        f.write(chunk)
                        done += len(chunk)
                        pct = done * 100 // total if total else 0
                        if pct // 10 != shown:
                            shown = pct // 10
                            print(f"  {dest.name}: {pct}% de {total / 1e6:.0f} MB", flush=True)
            if total and done != total:
                raise httpx.RemoteProtocolError("descarga incompleta")
            tmp.rename(dest)
            etag_file.unlink(missing_ok=True)
            return dest
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 416:  # parcial inservible: empezar de nuevo
                tmp.unlink(missing_ok=True)
            elif e.response.status_code < 500 and e.response.status_code != 429:
                raise
            stalled += 1
        except httpx.TransportError:
            got = tmp.stat().st_size if tmp.exists() else 0
            stalled = 0 if got > have else stalled + 1
        print(f"  {dest.name}: conexión interrumpida, reanudando…", flush=True)
        time.sleep(min(30, 3 * (stalled + 1)))
    raise RuntimeError(f"No se pudo descargar {url}. Lo ya recibido se conserva: vuelva a intentarlo")


def sii_empresas_file(client_year: int | None = None) -> str:
    """Nómina de empresas más reciente que el SII tenga publicada."""
    year = client_year or datetime.now(UTC).year
    for y in range(year, year - 4, -1):
        name = f"PUB_EMPRESAS_PJ_{y}.zip"
        r = httpx.head(SII_BASE + name, follow_redirects=True, timeout=30)
        if r.status_code == 200 and "zip" in r.headers.get("content-type", ""):
            return name
    raise RuntimeError("No se encontró una nómina de empresas reciente en el SII")


def load_osm(pbf: Path, con: sqlite3.Connection) -> Geocoder:
    import osmium
    import shapely
    from shapely import wkb

    print("Leyendo límites comunales…", flush=True)
    fab = osmium.geom.WKBFactory()
    shapes: dict[int, list] = {8: [], 4: []}
    rel_pois = []
    fp = osmium.FileProcessor(str(pbf)).with_areas(
        osmium.filter.TagFilter(("boundary", "administrative"), ("type", "multipolygon")))
    for o in fp:
        if not o.is_area() or o.from_way():
            continue
        t = o.tags
        lvl = t.get("admin_level")
        try:
            if t.get("boundary") == "administrative" and lvl in ("4", "8") and "name" in t:
                geom = wkb.loads(fab.create_multipolygon(o), hex=True)
                shapes[int(lvl)].append((t["name"], geom))
            elif is_organization(t):
                c = wkb.loads(fab.create_multipolygon(o), hex=True).representative_point()
                rel_pois.append((f"relation/{o.orig_id()}", c.y, c.x, o.timestamp.isoformat(), dict(t)))
        except RuntimeError:  # geometría inválida en OSM
            continue
    print(f"  {len(shapes[8])} comunas, {len(shapes[4])} regiones", flush=True)
    if len(shapes[8]) < 200:
        raise RuntimeError("El extracto no contiene los límites comunales esperados")

    print("Leyendo locales, calles y numeraciones…", flush=True)
    pois, addrs, streets = list(rel_pois), [], []
    for o in osmium.FileProcessor(str(pbf)).with_locations():
        if not len(o.tags) or o.is_relation():
            continue
        t = o.tags
        org, has_num = is_organization(t), "addr:housenumber" in t and "addr:street" in t
        road = o.is_way() and "highway" in t and "name" in t
        if not (org or has_num or road):
            continue
        if o.is_node():
            if not o.location.valid():
                continue
            pts = [(o.location.lat, o.location.lon)]
        else:
            pts = [(n.lat, n.lon) for n in o.nodes if n.location.valid()]
            if not pts:
                continue
        if road:
            streets.append((t["name"], pts))
            continue
        lat = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
        lon = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
        if has_num:
            addrs.append((t["addr:street"], t["addr:housenumber"], lat, lon))
        if org:
            pois.append((f"{'node' if o.is_node() else 'way'}/{o.id}", lat, lon, o.timestamp.isoformat(), dict(t)))

    trees = {lvl: shapely.STRtree([g for _, g in shapes[lvl]]) for lvl in (8, 4)}

    def names(coords: list[tuple[float, float]], lvl: int) -> list[str | None]:
        out: list[str | None] = [None] * len(coords)
        for i in range(0, len(coords), 50_000):
            part = coords[i:i + 50_000]
            pi, gi = trees[lvl].query(shapely.points([c[1] for c in part], [c[0] for c in part]), predicate="within")
            for a, b in zip(pi, gi):
                out[i + a] = shapes[lvl][b][0]
        return out

    coords = [(p[1], p[2]) for p in pois]
    con.executemany("INSERT OR IGNORE INTO osm VALUES (?,?,?,?,?,?,?)", (
        (i, la, lo, c, r, ts, json.dumps(tags, ensure_ascii=False))
        for (i, la, lo, ts, tags), c, r in zip(pois, names(coords, 8), names(coords, 4))))
    geo = Geocoder()
    for (st, num, la, lo), c in zip(addrs, names([(a[2], a[3]) for a in addrs], 8)):
        if c:
            geo.add_number(c, st, num, la, lo)
    for (st, pts), c in zip(streets, names([p[len(p) // 2] for _, p in streets], 8)):
        if c:
            geo.add_street(c, st, pts)
    print(f"  {len(pois)} organizaciones, {len(addrs)} direcciones, {len(streets)} tramos de calle", flush=True)
    return geo


def _rows(z: zipfile.ZipFile, name: str):
    with z.open(name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, "utf-8", errors="replace"), delimiter="\t", quoting=csv.QUOTE_NONE)


def _col(row: dict, prefix: str) -> str:
    return next((v for k, v in row.items() if k and normalize(k).startswith(prefix)), "") or ""


def load_sii(empresas_zip: Path, direcciones_zip: Path, geo: Geocoder, con: sqlite3.Connection) -> None:
    print("Leyendo empresas del SII…", flush=True)
    firms: dict[str, tuple] = {}
    with zipfile.ZipFile(empresas_zip) as z:
        it = _rows(z, z.namelist()[0])
        first = next(it)
        cols = {p: next((k for k in first if k and normalize(k).startswith(p)), None) for p in (
            "ano comercial", "rut", "dv", "razon social", "tramo segun ventas", "numero de trabajadores",
            "fecha termino", "rubro", "subrubro", "actividad", "comuna", "region")}
        missing = [p for p, k in cols.items() if k is None]
        if missing:
            raise RuntimeError(f"El SII cambió el formato del archivo; faltan columnas: {missing}")
        g = lambda r, p: (r.get(cols[p]) or "").strip()  # noqa: E731
        for r in (x for part in ([first], it) for x in part):
            if g(r, "fecha termino"):  # giro terminado
                continue
            w = g(r, "numero de trabajadores")
            firms[g(r, "rut")] = (g(r, "dv"), g(r, "razon social"), g(r, "tramo segun ventas"),
                                  int(w) if w.isdigit() else None, sys.intern(g(r, "rubro")),
                                  sys.intern(g(r, "subrubro")), sys.intern(g(r, "actividad")), g(r, "ano comercial"))
    print(f"  {len(firms)} empresas con giro vigente. Ubicando direcciones…", flush=True)

    latest: dict[str, tuple] = {}
    branches: dict[tuple, tuple] = {}
    with zipfile.ZipFile(direcciones_zip) as z:
        for member in z.namelist():
            for r in _rows(z, member):
                if r["VIGENCIA"] != "S" or r["RUT"] not in firms:
                    continue
                val = (r["FECHA"] or "", r["CALLE"] or "", r["NUMERO"] or "", r["COMUNA"] or "", sys.intern(r["REGION"] or ""),
                       " ".join(x for x in (r["BLOQUE"], r["DEPARTAMENTO"], r["VILLA_POBLACION"]) if x and x.strip(". ")))
                if r["TIPO_DIRECCION"] == "SUCURSAL":
                    branches[(r["RUT"], val[1], val[2], val[3])] = val
                elif r["RUT"] not in latest or val[0] > latest[r["RUT"]][0]:
                    latest[r["RUT"]] = val

    def out():
        for tipo, items in (("matriz", latest.items()), ("sucursal", ((k[0], v) for k, v in branches.items()))):
            for rut, (fecha, calle, num, comuna, region, extra) in items:
                dv, nombre, tramo, trab, rubro, sub, act, anio = firms[rut]
                pos = geo.locate(comuna, calle, num)
                rid = f"{rut}-{dv}"
                ext = rid if tipo == "matriz" else f"{rid}|{normalize(calle)} {normalize(num)}|{normalize(comuna)}"[:200]
                yield (ext, rid, nombre, tipo, tramo, trab, rubro, sub, act, " ".join(f"{calle} {num} {extra}".split()),
                       comuna, comuna_key(comuna), region, fecha, anio, int(tramo not in ("", "1") or bool(trab)),
                       *(pos or (None, None, None)))

    con.executemany(f"INSERT OR IGNORE INTO sii VALUES ({','.join('?' * 19)})", out())


def build(workdir: Path, keep: bool = False) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    target = db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    print("Descargando datos públicos…", flush=True)
    empresas = sii_empresas_file()
    files = [download(OSM_URL, workdir / "chile-latest.osm.pbf"), download(SII_BASE + empresas, workdir / empresas),
             download(SII_BASE + SII_DIRECCIONES, workdir / SII_DIRECCIONES)]
    tmp = target.with_suffix(".nuevo")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    geo = load_osm(files[0], con)
    load_sii(files[1], files[2], geo, con)
    con.executescript("CREATE INDEX ix_osm_pos ON osm(lat, lon); CREATE INDEX ix_sii_pos ON sii(lat, lon);"
                      "CREATE INDEX ix_sii_comuna ON sii(comuna_key);")
    one = lambda q: con.execute(q).fetchone()[0]  # noqa: E731
    info = {"generado": datetime.now(UTC).isoformat(), "sii_archivo": empresas, "osm": one("SELECT count(*) FROM osm"),
            "sii": one("SELECT count(*) FROM sii"), "sii_ubicadas": one("SELECT count(*) FROM sii WHERE lat IS NOT NULL")}
    con.executemany("INSERT INTO meta VALUES (?,?)", [(k, str(v)) for k, v in info.items()])
    con.commit()
    con.close()
    os.replace(tmp, target)
    if not keep:
        for f in files:
            f.unlink(missing_ok=True)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Descarga y construye el mapa local de empresas de Chile")
    ap.add_argument("--descargas", type=Path, help="carpeta para los archivos descargados (se reutilizan si ya están)")
    ap.add_argument("--conservar", action="store_true", help="no borrar los archivos descargados al terminar")
    a = ap.parse_args()
    res = build(a.descargas or get_settings().storage_dir / "mapa" / "descargas", a.conservar)
    print("LISTO:", json.dumps(res, ensure_ascii=False), flush=True)
