"""OpenStreetMap: Overpass API (búsqueda de organizaciones) y Nominatim (geocodificación)."""
import threading
import time
from datetime import datetime

import httpx

from app.core.config import get_settings
from app.services.connectors.base import CompanyCandidate, Connector, http_headers
from app.services.taxonomy import classify_osm

AMENITIES = {
    "restaurant", "cafe", "fast_food", "bar", "pub", "food_court", "ice_cream", "nightclub", "casino", "bank",
    "bureau_de_change", "money_transfer", "clinic", "doctors", "dentist", "pharmacy", "hospital", "veterinary",
    "nursing_home", "social_facility", "childcare", "kindergarten", "school", "college", "university",
    "driving_school", "language_school", "music_school", "training", "fuel", "car_wash", "car_rental",
    "vehicle_inspection", "marketplace", "cinema", "theatre", "events_venue", "conference_centre", "studio",
    "coworking_space", "internet_cafe", "post_office", "funeral_hall", "animal_boarding", "recycling_centre"}
TOURISM = {"hotel", "hostel", "guest_house", "motel", "apartment", "chalet", "camp_site"}
LEISURE = {"fitness_centre", "sports_centre", "bowling_alley", "amusement_arcade", "dance", "escape_game"}
POI_KEYS = ("shop", "office", "craft", "industrial", "healthcare")
AMENITY_RE, TOURISM_RE, LEISURE_RE = ("|".join(sorted(x)) for x in (AMENITIES, TOURISM, LEISURE))


def is_organization(t) -> bool:
    """Mismo criterio para Overpass y para el mapa local: organizaciones con nombre, no mobiliario ni lugares."""
    if "name" not in t or t.get("shop") == "vacant" or t.get("office") == "vacant":
        return False
    return (any(k in t for k in POI_KEYS) or t.get("man_made") == "works" or t.get("amenity") in AMENITIES
            or t.get("tourism") in TOURISM or t.get("leisure") in LEISURE)


MAX_ELEMENTS = 2500


def build_overpass_query(lat: float, lon: float, radius_m: int) -> str:
    a = f"(around:{int(radius_m)},{lat:.6f},{lon:.6f})"
    return f"""[out:json][timeout:90];
(
  nwr{a}["name"]["shop"];
  nwr{a}["name"]["office"];
  nwr{a}["name"]["craft"];
  nwr{a}["name"]["industrial"];
  nwr{a}["name"]["man_made"="works"];
  nwr{a}["name"]["healthcare"];
  nwr{a}["name"]["tourism"~"^({TOURISM_RE})$"];
  nwr{a}["name"]["amenity"~"^({AMENITY_RE})$"];
  nwr{a}["name"]["leisure"~"^({LEISURE_RE})$"];
);
out center meta {MAX_ELEMENTS};"""


def _first(tags: dict, *keys: str) -> str | None:
    for k in keys:
        if tags.get(k):
            return tags[k].strip()
    return None


def parse_overpass(data: dict) -> list[CompanyCandidate]:
    out = []
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        name = tags.get("name")
        if not name:
            continue
        lat = el.get("lat") or (el.get("center") or {}).get("lat")
        lon = el.get("lon") or (el.get("center") or {}).get("lon")
        rubro, activity = classify_osm(tags)
        street = " ".join(x for x in [tags.get("addr:street"), tags.get("addr:housenumber")] if x)
        social = {k.split(":", 1)[1]: v for k, v in tags.items()
                  if k in ("contact:facebook", "contact:instagram", "contact:linkedin", "contact:twitter")}
        ts = el.get("timestamp")
        out.append(CompanyCandidate(
            source="osm",
            external_id=f"{el['type']}/{el['id']}",
            source_url=f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
            name=name.strip(),
            lat=lat, lon=lon,
            address=street or tags.get("addr:full"),
            comuna=_first(tags, "addr:city", "addr:municipality"),
            region=_first(tags, "addr:state", "addr:province"),
            phone=_first(tags, "phone", "contact:phone", "contact:mobile"),
            email=_first(tags, "email", "contact:email"),
            website=_first(tags, "website", "contact:website", "url"),
            social_links=social or None,
            rubro=rubro,
            activity=activity,
            opening_hours=tags.get("opening_hours"),
            legal_name=tags.get("official_name") or tags.get("operator"),
            source_updated_at=datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None,
            confidence=0.6,
            tags=tags,
        ))
    return out


class OverpassConnector(Connector):
    name = "osm"
    label = "OpenStreetMap"
    description = "Organizaciones con nombre registradas por la comunidad OSM: comercios, oficinas, industrias, servicios."
    docs_url = "https://wiki.openstreetmap.org/wiki/Overpass_API"

    def search_area(self, lat, lon, radius_m):
        from app.services.connectors import mapa_local

        if mapa_local.available():
            cands = mapa_local.search_osm(lat, lon, radius_m)
            return cands, f"{len(cands)} registros del mapa local ({mapa_local.meta().get('generado', '')[:10]})"
        s = get_settings()
        query = build_overpass_query(lat, lon, radius_m)
        errors = []
        for url in [u.strip() for u in s.overpass_url.split(",") if u.strip()]:
            try:
                r = httpx.post(url, data={"data": query}, headers=http_headers(), timeout=s.overpass_timeout_s)
                r.raise_for_status()
                if "json" not in r.headers.get("content-type", ""):
                    # Overpass informa sobrecarga o errores de ejecución como HTML
                    import re as _re
                    txt = _re.sub(r"<[^>]+>", " ", r.text)
                    m = _re.search(r"(?:Error|runtime error)[^.]{0,160}", txt)
                    raise ValueError(m.group(0).strip() if m else "respuesta no JSON")
                data = r.json()
                # Algunos servidores responden 200 con {"error": ...} (p. ej., IP bloqueada): no es «sin resultados».
                remark = str(data.get("remark") or "")
                problem = data.get("error") or (remark if "error" in remark.lower() else None)
                if problem:
                    raise ValueError(str(problem))
                return parse_overpass(data)
            except (httpx.HTTPError, ValueError) as e:
                if isinstance(e, httpx.HTTPStatusError):
                    detail = f"HTTP {e.response.status_code}"
                else:
                    detail = str(e) if isinstance(e, ValueError) else type(e).__name__
                errors.append(f"{url.split('/')[2]}: {detail[:160]}")
        raise RuntimeError("ningún servidor Overpass respondió (" + "; ".join(errors) + ")")


# ───────── Nominatim (política: máx. 1 solicitud/segundo, User-Agent identificable) ─────────
_nominatim_lock = threading.Lock()
_last_call = [0.0]


def _nominatim_get(path: str, params: dict) -> list | dict:
    s = get_settings()
    with _nominatim_lock:
        wait = 1.05 - (time.monotonic() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        if s.nominatim_email:
            params = {**params, "email": s.nominatim_email}
        r = httpx.get(f"{s.nominatim_url}/{path}", params={**params, "format": "jsonv2"},
                      headers=http_headers(), timeout=30)
        _last_call[0] = time.monotonic()
    r.raise_for_status()
    return r.json()


def _addr_parts(address: dict) -> tuple[str | None, str | None]:
    comuna = (address.get("city") or address.get("town") or address.get("village")
              or address.get("municipality") or address.get("suburb"))
    return comuna, address.get("state")


def geocode(query: str, country: str = "cl", limit: int = 6, viewbox: list[float] | None = None) -> list[dict]:
    """viewbox = [sur, norte, oeste, este] (formato boundingbox de Nominatim) restringe la búsqueda a esa zona."""
    params = {"q": query, "countrycodes": country, "limit": limit, "addressdetails": 1}
    if viewbox and len(viewbox) == 4:
        s_, n_, w_, e_ = viewbox
        params |= {"viewbox": f"{w_},{n_},{e_},{s_}", "bounded": 1}
    res = _nominatim_get("search", params)
    out = []
    for item in res:
        comuna, region = _addr_parts(item.get("address") or {})
        out.append({"label": item.get("display_name"), "lat": float(item["lat"]), "lon": float(item["lon"]),
                    "type": item.get("type"), "category": item.get("category"), "comuna": comuna, "region": region,
                    "boundingbox": [float(x) for x in item.get("boundingbox", [])],
                    "source": "Nominatim (OpenStreetMap)",
                    "source_url": f"https://www.openstreetmap.org/{item.get('osm_type')}/{item.get('osm_id')}"})
    return out


def reverse(lat: float, lon: float) -> dict:
    item = _nominatim_get("reverse", {"lat": lat, "lon": lon, "zoom": 16, "addressdetails": 1})
    if not isinstance(item, dict) or "error" in item:
        return {}
    comuna, region = _addr_parts(item.get("address") or {})
    return {"label": item.get("display_name"), "comuna": comuna, "region": region}
