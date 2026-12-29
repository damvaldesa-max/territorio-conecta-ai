import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api import serializers as S
from app.core.db import get_db
from app.core.security import require
from app.models import CompatibilityAnalysis, Company, SearchResult, TerritorialSearch
from app.schemas import SearchRequest
from app.services.companies import territorial_search
from app.services.connectors import connectors_info
from app.services.connectors.osm import geocode, reverse

router = APIRouter(prefix="/territory", tags=["inteligencia territorial"])

# Regiones de Chile (división político-administrativa vigente, 16 regiones) con su capital regional
REGIONES_CL = [
    ("Arica y Parinacota", "Arica"), ("Tarapacá", "Iquique"), ("Antofagasta", "Antofagasta"),
    ("Atacama", "Copiapó"), ("Coquimbo", "La Serena"), ("Valparaíso", "Valparaíso"),
    ("Metropolitana de Santiago", "Santiago"), ("Libertador General Bernardo O'Higgins", "Rancagua"),
    ("Maule", "Talca"), ("Ñuble", "Chillán"), ("Biobío", "Concepción"), ("La Araucanía", "Temuco"),
    ("Los Ríos", "Valdivia"), ("Los Lagos", "Puerto Montt"),
    ("Aysén del General Carlos Ibáñez del Campo", "Coyhaique"),
    ("Magallanes y de la Antártica Chilena", "Punta Arenas"),
]


@router.get("/regions")
def regions():
    return [{"name": n, "capital": c} for n, c in REGIONES_CL]


@router.get("/connectors")
def connectors(_=Depends(require("companies.read"))):
    return connectors_info()


@router.get("/geocode")
def geocode_ep(q: str = Query(min_length=3, max_length=200), _=Depends(require("companies.read"))):
    try:
        return geocode(q if "chile" in q.lower() else f"{q}, Chile")
    except httpx.HTTPError as e:
        raise HTTPException(503, f"Nominatim no disponible: {e}")


@router.get("/reverse")
def reverse_ep(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
               _=Depends(require("companies.read"))):
    try:
        return reverse(lat, lon)
    except httpx.HTTPError as e:
        raise HTTPException(503, f"Nominatim no disponible: {e}")


def _search_out(s: TerritorialSearch) -> dict:
    return {"id": s.id, "name": s.name, "label": s.label, "lat": s.lat, "lon": s.lon, "radius_m": s.radius_m,
            "params": s.params, "results_count": s.results_count, "new_count": s.new_count,
            "sources_status": s.sources_status, "schedule": s.schedule, "created_at": S.iso(s.created_at)}


@router.post("/search")
def search(body: SearchRequest, db: Session = Depends(get_db), user=Depends(require("territory.search"))):
    try:
        s = territorial_search(db, user.id, body.model_dump(exclude_none=True))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except httpx.HTTPError as e:
        raise HTTPException(503, f"Servicio de geocodificación no disponible: {e}")
    if body.schedule:
        s.schedule = body.schedule
        db.commit()
    return {**_search_out(s), "results": search_results(s.id, db)}


@router.get("/searches")
def history(limit: int = 30, db: Session = Depends(get_db), _=Depends(require("companies.read"))):
    rows = db.scalars(select(TerritorialSearch).order_by(TerritorialSearch.created_at.desc()).limit(limit))
    return [_search_out(s) for s in rows]


@router.get("/searches/{search_id}")
def get_search(search_id: int, db: Session = Depends(get_db), _=Depends(require("companies.read"))):
    s = db.get(TerritorialSearch, search_id)
    if not s:
        raise HTTPException(404, "Búsqueda no encontrada")
    return {**_search_out(s), "results": search_results(s.id, db)}


def search_results(search_id: int, db: Session) -> list[dict]:
    rows = db.execute(select(SearchResult, Company).join(Company, Company.id == SearchResult.company_id)
                      .options(selectinload(Company.sources)).where(SearchResult.search_id == search_id)).all()
    # Primero lo ubicado en el radio (por cercanía); al final lo que solo se conoce a nivel de comuna
    rows = sorted(rows, key=lambda x: (x[0].distance_m is None, x[0].distance_m or 0, x[0].id))
    best: dict[int, CompatibilityAnalysis] = {}
    in_search = select(SearchResult.company_id).where(SearchResult.search_id == search_id)
    for a in db.scalars(select(CompatibilityAnalysis).where(CompatibilityAnalysis.company_id.in_(in_search))):
        if a.company_id not in best or a.score > best[a.company_id].score:
            best[a.company_id] = a
    return [{**S.company_summary(c, r.distance_m, best.get(c.id)), "is_new": r.is_new} for r, c in rows]
