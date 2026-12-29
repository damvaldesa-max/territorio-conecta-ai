"""Gestión de empresas: deduplicación, trazabilidad por campo, búsqueda territorial y enriquecimiento."""
import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from app.core.db import utcnow
from app.models import Company, CompanySource, SearchResult, TerritorialSearch
from app.services import geo
from app.services.connectors import AREA_CONNECTORS
from app.services.connectors.base import CompanyCandidate
from app.services.connectors.direcciones import comuna_key
from app.services.connectors.mapa_local import SiiMapConnector
from app.services.connectors.sii import SOURCE_URL as SII_URL, iter_rows, name_key, name_similarity
from app.services.connectors.website import fetch_website
from app.services.events import audit
from app.services.taxonomy import normalize

log = logging.getLogger("empresas")

DEDUPE_DISTANCE_M = 150
TRACKED_FIELDS = ["name", "legal_name", "address", "comuna", "region", "phone", "email", "website", "rubro",
                  "activity", "opening_hours", "rut", "size", "workers", "activity_code", "description",
                  "social_links"]


def make_dedupe_key(name: str) -> str:
    return name_key(name)[:200]


def _set_field(c: Company, field: str, value, source: str, url: str | None, overwrite: bool = False) -> bool:
    if value in (None, "", {}, []):
        return False
    prov = dict(c.field_provenance or {})
    current = getattr(c, field)
    owner = (prov.get(field) or {}).get("source")
    # Nunca sobrescribir datos ingresados o verificados manualmente
    if current not in (None, "", "otros", "desconocido") and not overwrite and owner != source:
        return False
    if owner == "registro_manual" and source != "registro_manual":
        return False
    setattr(c, field, value)
    prov[field] = {"source": source, "url": url, "retrieved_at": utcnow().isoformat()}
    c.field_provenance = prov
    return True


def provenance_of(c: Company, field: str) -> str | None:
    return ((c.field_provenance or {}).get(field) or {}).get("source")


def recompute_confidence(c: Company) -> None:
    sources = c.sources or []
    p_wrong = 1.0
    for s in sources:
        p_wrong *= 1 - s.confidence
    c.confidence = round(min(0.95, 1 - p_wrong), 2) if sources else 0.4
    if c.verification_status != "verificado":
        independent = {s.source for s in sources if s.source not in ("registro_manual",)}
        c.verification_status = "parcialmente_verificado" if len(independent) >= 2 else "no_verificado"


def _pick_duplicate(nearby, key: str, rut: str | None) -> Company | None:
    """Mejor coincidencia por nombre entre empresas cercanas. Con RUT distinto nunca son la misma empresa."""
    if not key:
        return None
    best, best_sim = None, 0.0
    matcher = SequenceMatcher(b=key)
    for c in nearby:
        if rut and c.rut and c.rut != rut:
            continue
        other = c.dedupe_key or ""
        if other == key:
            return c
        if not other:
            continue
        matcher.set_seq1(other)
        if matcher.real_quick_ratio() < 0.85 or matcher.quick_ratio() < 0.85:
            continue
        sim = matcher.ratio()
        if sim > best_sim:
            best, best_sim = c, sim
    return best if best_sim >= 0.85 else None


def _same_place(c: Company, lat: float | None, lon: float | None) -> bool:
    """Una sucursal lejana comparte RUT con la matriz, pero es otro punto del territorio."""
    return (c.lat is None or lat is None
            or geo.haversine_m(c.lat, c.lon, lat, lon) <= DEDUPE_DISTANCE_M)


def _only_in_comuna(options, comuna: str | None, rut: str | None) -> Company | None:
    """Mismo nombre y comuna cuando a uno de los registros le falta la posición: solo si el resultado es único."""
    com = comuna_key(comuna or "")
    hits = {c.id or id(c): c for c in options
            if com and comuna_key(c.comuna or "") == com and not (rut and c.rut and c.rut != rut)}
    return next(iter(hits.values())) if len(hits) == 1 else None


def find_duplicate(db: Session, name: str, lat: float | None, lon: float | None, rut: str | None = None,
                   comuna: str | None = None) -> Company | None:
    if rut:
        for hit in db.scalars(select(Company).where(Company.rut == rut)):
            if _same_place(hit, lat, lon):
                return hit
    key = make_dedupe_key(name)
    if not key:
        return None
    same_key = select(Company).where(Company.dedupe_key == key)
    if lat is None or lon is None:
        if comuna:
            return _only_in_comuna(db.scalars(same_key), comuna, rut)
        hits = db.scalars(same_key.where(Company.lat.is_(None)))
        return next((c for c in hits if not (rut and c.rut and c.rut != rut)), None)
    la1, lo1, la2, lo2 = geo.bbox(lat, lon, DEDUPE_DISTANCE_M)
    near = db.scalars(select(Company).where(and_(Company.lat.between(la1, la2), Company.lon.between(lo1, lo2)))).all()
    return (_pick_duplicate(near, key, rut)
            or _only_in_comuna(db.scalars(same_key.where(Company.lat.is_(None))), comuna, rut))


class CompanyIndex:
    """Empresas y fuentes existentes precargadas: permite fusionar miles de candidatos sin una consulta por cada uno."""

    CELL = 0.002  # ~220 m: las celdas vecinas cubren DEDUPE_DISTANCE_M

    def __init__(self, db: Session, cands: list[CompanyCandidate]):
        self.sources: dict[tuple[str, str], Company] = {}
        self.grid: dict[tuple[int, int], list[Company]] = defaultdict(list)
        self.by_rut: dict[str, list[Company]] = defaultdict(list)
        self.by_key: dict[str, list[Company]] = defaultdict(list)
        self._known: set[int] = set()
        load = selectinload(Company.sources)

        def chunks(values):
            vals = sorted(values)
            return (vals[i:i + 900] for i in range(0, len(vals), 900))

        for src in {c.source for c in cands}:
            for part in chunks({c.external_id for c in cands if c.source == src}):
                for c in db.scalars(select(Company).join(CompanySource).options(load).where(
                        CompanySource.source == src, CompanySource.external_id.in_(part))):
                    self.add(c)
        for part in chunks({c.rut for c in cands if c.rut}):
            for c in db.scalars(select(Company).options(load).where(Company.rut.in_(part))):
                self.add(c)
        for part in chunks({make_dedupe_key(c.name) for c in cands}):
            for c in db.scalars(select(Company).options(load).where(Company.dedupe_key.in_(part))):
                self.add(c)
        pts = [(c.lat, c.lon) for c in cands if c.lat is not None and c.lon is not None]
        if pts:
            pad = self.CELL * 2
            for c in db.scalars(select(Company).options(load).where(
                    Company.lat.between(min(p[0] for p in pts) - pad, max(p[0] for p in pts) + pad),
                    Company.lon.between(min(p[1] for p in pts) - pad, max(p[1] for p in pts) + pad))):
                self.add(c)

    def _cell(self, lat, lon):
        return int(lat // self.CELL), int(lon // self.CELL)

    def add(self, c: Company) -> None:
        if id(c) in self._known:
            return
        self._known.add(id(c))
        for s in c.sources:
            self.sources[(s.source, s.external_id)] = c
        if c.rut:
            self.by_rut[c.rut].append(c)
        if c.dedupe_key:
            self.by_key[c.dedupe_key].append(c)
        if c.lat is not None:
            self.grid[self._cell(c.lat, c.lon)].append(c)

    def placed(self, c: Company) -> None:
        self.grid[self._cell(c.lat, c.lon)].append(c)

    def find(self, cand: CompanyCandidate) -> Company | None:
        for c in self.by_rut.get(cand.rut or "", []):
            if _same_place(c, cand.lat, cand.lon):
                return c
        key = make_dedupe_key(cand.name)
        if not key:
            return None
        if cand.lat is None or cand.lon is None:
            return _only_in_comuna(self.by_key.get(key, []), cand.comuna, cand.rut)
        y, x = self._cell(cand.lat, cand.lon)
        near = [c for dy in (-1, 0, 1) for dx in (-1, 0, 1) for c in self.grid.get((y + dy, x + dx), [])
                if geo.haversine_m(c.lat, c.lon, cand.lat, cand.lon) <= DEDUPE_DISTANCE_M]
        return (_pick_duplicate(near, key, cand.rut)
                or _only_in_comuna([c for c in self.by_key.get(key, []) if c.lat is None], cand.comuna, cand.rut))


def upsert_candidate(db: Session, cand: CompanyCandidate, index: CompanyIndex | None = None) -> tuple[Company, bool]:
    """Inserta o fusiona un candidato. Devuelve (empresa, es_nueva). Con index no consulta ni hace flush."""
    if index is not None:
        owner = index.sources.get((cand.source, cand.external_id))
        src = next((s for s in owner.sources if (s.source, s.external_id) == (cand.source, cand.external_id)),
                   None) if owner else None
    else:
        src = db.scalar(select(CompanySource).where(CompanySource.source == cand.source,
                                                    CompanySource.external_id == cand.external_id))
    created = False
    if src:
        company = src.company
        src.retrieved_at = utcnow()
        src.source_updated_at = cand.source_updated_at
        src.raw = cand.raw or cand.tags
        src.source_url = cand.source_url
    else:
        company = (index.find(cand) if index is not None
                   else find_duplicate(db, cand.name, cand.lat, cand.lon, cand.rut, cand.comuna))
        if company is None:
            company = Company(name=cand.name, lat=cand.lat, lon=cand.lon, dedupe_key=make_dedupe_key(cand.name),
                              field_provenance={}, tags=cand.tags or None)
            db.add(company)
            created = True
        company.sources.append(CompanySource(source=cand.source, external_id=cand.external_id,
                                             source_url=cand.source_url, source_updated_at=cand.source_updated_at,
                                             confidence=cand.confidence, raw=cand.raw or cand.tags))
    same_source = lambda f: provenance_of(company, f) == cand.source  # noqa: E731
    for f in TRACKED_FIELDS:
        val = getattr(cand, f, None)
        if f == "size" and val == "desconocido":
            continue
        # La actividad declarada al SII es más precisa que la etiqueta técnica de OSM («amenity=bank»)
        official = f == "activity" and cand.source == "sii_nomina" and provenance_of(company, f) == "osm"
        _set_field(company, f, val, cand.source, cand.source_url, overwrite=same_source(f) or created or official)
    if created and cand.name:
        prov = dict(company.field_provenance or {})
        prov["name"] = {"source": cand.source, "url": cand.source_url, "retrieved_at": utcnow().isoformat()}
        company.field_provenance = prov
    if cand.size and cand.size != "desconocido":
        company.size_source = cand.size_source
    if company.lat is None and cand.lat is not None:
        company.lat, company.lon = cand.lat, cand.lon
        precision = (cand.tags or {}).get("precision_ubicacion", "exacta")
        company.tags = {**(company.tags or {}), "precision_ubicacion": precision}
        if index is not None and not created:
            index.placed(company)
    company.last_updated_at = utcnow()
    if index is not None:
        index.sources[(cand.source, cand.external_id)] = company
        index.add(company)
        if cand.rut and company not in index.by_rut[cand.rut]:
            index.by_rut[cand.rut].append(company)
    else:
        db.flush()
    recompute_confidence(company)
    return company, created


def resolve_center(params: dict) -> tuple[float, float, str]:
    from app.services.connectors.osm import geocode

    if params.get("lat") is not None and params.get("lon") is not None:
        lat, lon = float(params["lat"]), float(params["lon"])
        if not geo.valid_coords(lat, lon):
            raise ValueError("Coordenadas fuera de rango")
        return lat, lon, params.get("label") or f"{lat:.5f}, {lon:.5f}"
    query = params.get("address") or ", ".join(x for x in [params.get("comuna"), params.get("region")] if x)
    if not query:
        raise ValueError("Indique coordenadas, dirección, comuna o región")
    hits = geocode(query + ", Chile" if "chile" not in normalize(query) else query)
    if not hits:
        raise ValueError(f"No se encontró la ubicación «{query}» en Nominatim")
    best = pick_geocode_hit(hits, query, params.get("comuna"))
    if best is None:
        # Ningún resultado cae en la comuna indicada: reintentar acotado a la extensión de esa comuna.
        place = params.get("comuna") or query.split(",")[-1].strip()
        area = next((h for h in geocode(f"{place}, Chile", limit=3) if h.get("boundingbox")), None)
        if area:
            scoped = geocode(query.split(",")[0] if not params.get("comuna") else query, viewbox=area["boundingbox"])
            if scoped:
                best = scoped[0]
        best = best or hits[0]
    return best["lat"], best["lon"], best["label"]


def pick_geocode_hit(hits: list[dict], query: str, comuna: str | None = None) -> dict | None:
    """Devuelve el resultado cuya comuna coincide con algún término de la consulta (None si ninguno coincide).

    Evita, p. ej., que «Plaza de Armas, Talca» resuelva a una plaza de otra comuna de la provincia de Talca.
    """
    terms = {normalize(t) for t in query.split(",")[1:] if t.strip()} | ({normalize(comuna)} if comuna else set())
    terms.discard("chile")
    if not terms:
        return hits[0]
    for h in hits:
        if h.get("comuna") and normalize(h["comuna"]) in terms:
            return h
    return None


def territorial_search(db: Session, user_id: int | None, params: dict) -> TerritorialSearch:
    lat, lon, label = resolve_center(params)
    radius_m = int(float(params.get("radius_km", 2)) * 1000)
    if not 100 <= radius_m <= 100_000:
        raise ValueError("El radio debe estar entre 0,1 y 100 km")
    wanted = set(params.get("sources") or [c.name for c in AREA_CONNECTORS])
    connectors = [c for c in AREA_CONNECTORS if c.name in wanted]
    with ThreadPoolExecutor(max_workers=len(connectors) or 1) as ex:
        results = list(ex.map(lambda c: c.run(lat, lon, radius_m), connectors))
    if params.get("include_comuna", True) and SiiMapConnector.name in wanted:
        extra = SiiMapConnector().comuna(lat, lon)
        if extra:
            results.append(extra)

    search = TerritorialSearch(user_id=user_id, params=params, lat=lat, lon=lon, radius_m=radius_m, label=label,
                               name=params.get("name"), sources_status=[r.summary() for r in results])
    db.add(search)
    db.flush()
    cands = [cand for r in results for cand in r.candidates]
    index = CompanyIndex(db, cands)
    with db.no_autoflush:
        merged = [upsert_candidate(db, cand, index) for cand in cands]
    db.flush()
    seen: dict[int, tuple[float | None, bool]] = {}
    for company, is_new in merged:
        dist = geo.haversine_m(lat, lon, company.lat, company.lon) if company.lat is not None else None
        seen.setdefault(company.id, (dist, is_new))
    # Incluir empresas ya registradas (otras búsquedas o ingreso manual) dentro del radio
    la1, lo1, la2, lo2 = geo.bbox(lat, lon, radius_m)
    for c in db.scalars(select(Company).where(Company.lat.between(la1, la2), Company.lon.between(lo1, lo2))):
        d = geo.haversine_m(lat, lon, c.lat, c.lon)
        if d <= radius_m and c.id not in seen:
            seen[c.id] = (d, False)
    for cid, (dist, is_new) in list(seen.items()):
        if dist is not None and dist > radius_m * 1.05:
            seen.pop(cid)
            continue
        db.add(SearchResult(search_id=search.id, company_id=cid, distance_m=dist, is_new=is_new))
    search.results_count = len(seen)
    search.new_count = sum(1 for _, n in seen.values() if n)
    audit(db, user_id, "busqueda.completada", "busqueda", search.id,
          {"label": label, "radio_km": radius_m / 1000, "resultados": search.results_count,
           "nuevas": search.new_count, "fuentes": [r.summary() for r in results]})
    db.commit()
    return search


def enrich_from_website(db: Session, company: Company, user_id: int | None = None) -> dict:
    if not company.website:
        raise ValueError("La empresa no tiene sitio web registrado")
    data = fetch_website(company.website)
    company.website_data = data
    url = data["final_url"]
    if data.get("emails"):
        _set_field(company, "email", data["emails"][0], "sitio_web", url)
    if data.get("phones"):
        _set_field(company, "phone", data["phones"][0], "sitio_web", url)
    if data.get("description"):
        _set_field(company, "description", data["description"], "sitio_web", url)
    if data.get("social"):
        merged = {**(company.social_links or {}), **data["social"]}
        company.social_links = merged
    ext = url.split("//", 1)[-1].split("/", 1)[0]
    src = db.scalar(select(CompanySource).where(CompanySource.source == "sitio_web", CompanySource.external_id == ext))
    if src is None:
        company.sources.append(CompanySource(source="sitio_web", external_id=ext, source_url=url, confidence=0.8,
                                             raw={k: data[k] for k in ("title", "https", "status_code")}))
    elif src.company_id == company.id:
        src.retrieved_at = utcnow()
    company.last_updated_at = utcnow()
    db.flush()
    recompute_confidence(company)
    audit(db, user_id, "empresa.actualizada", "empresa", company.id, {"fuente": "sitio_web"})
    db.commit()
    return data


def import_sii_nomina(db: Session, content: bytes, filename: str, user_id: int | None,
                      only_comunas: list[str] | None = None) -> dict:
    """Cruza la nómina del SII con las empresas ya registradas. No crea empresas sin ubicación."""
    companies = db.scalars(select(Company)).all()
    by_comuna: dict[str, list[Company]] = {}
    for c in companies:
        by_comuna.setdefault(normalize(c.comuna or ""), []).append(c)
    by_rut = {c.rut: c for c in companies if c.rut}
    comuna_filter = {normalize(x) for x in only_comunas} if only_comunas else set(by_comuna) - {""}
    stats = {"filas_leidas": 0, "filas_en_comunas": 0, "coincidencias_exactas": 0, "coincidencias_aproximadas": 0,
             "actualizadas": []}
    for row in iter_rows(content, filename):
        stats["filas_leidas"] += 1
        com = normalize(row.get("comuna", ""))
        target = by_rut.get(row.get("rut") or "")
        sim = 1.0 if target else 0.0
        if target is None:
            if comuna_filter and com not in comuna_filter:
                continue
            stats["filas_en_comunas"] += 1
            for c in by_comuna.get(com, []):
                s = max(name_similarity(c.name, row["razon_social"]),
                        name_similarity(c.legal_name or "", row["razon_social"]))
                if s > sim:
                    target, sim = c, s
        if target is None or sim < 0.9:
            continue
        exact = sim >= 0.999
        stats["coincidencias_exactas" if exact else "coincidencias_aproximadas"] += 1
        conf = 0.9 if exact else 0.6
        ext = row.get("rut") or f"{name_key(row['razon_social'])}|{com}"
        if not db.scalar(select(CompanySource).where(CompanySource.source == "sii_nomina",
                                                     CompanySource.external_id == ext)):
            target.sources.append(CompanySource(source="sii_nomina", external_id=ext, source_url=SII_URL,
                                                confidence=conf, raw={**row, "similitud_nombre": round(sim, 3)}))
        label = "SII – Nómina de Personas Jurídicas" + ("" if exact else " (coincidencia aproximada, verificar)")
        _set_field(target, "legal_name", row["razon_social"], "sii_nomina", SII_URL, overwrite=True)
        _set_field(target, "rut", row.get("rut"), "sii_nomina", SII_URL)
        if row.get("actividad"):
            _set_field(target, "activity", row["actividad"], "sii_nomina", SII_URL, overwrite=True)
        _set_field(target, "activity_code", row.get("codigo_actividad"), "sii_nomina", SII_URL)
        if row.get("trabajadores", "").isdigit():
            _set_field(target, "workers", int(row["trabajadores"]), "sii_nomina", SII_URL, overwrite=True)
        if row["size"] != "desconocido":
            _set_field(target, "size", row["size"], "sii_nomina", SII_URL, overwrite=True)
            target.size_source = f"{label}: tramo de ventas {row.get('tramo')}"
        target.last_updated_at = utcnow()
        recompute_confidence(target)
        stats["actualizadas"].append({"id": target.id, "nombre": target.name, "razon_social": row["razon_social"],
                                      "similitud": round(sim, 3)})
    audit(db, user_id, "empresa.actualizada", "importacion_sii", None,
          {k: v for k, v in stats.items() if k != "actualizadas"} | {"n_actualizadas": len(stats["actualizadas"])})
    db.commit()
    return stats
