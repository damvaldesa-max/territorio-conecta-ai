"""Google Places API (New) — Nearby Search. Solo se activa con GOOGLE_PLACES_API_KEY.

Nota de términos de uso: Google limita el almacenamiento de contenido de Places. El place_id puede
almacenarse indefinidamente; el resto de los campos debe refrescarse periódicamente. La plataforma
registra la fecha de consulta para facilitar ese control.
"""
import math
from concurrent.futures import ThreadPoolExecutor

import httpx

from app.core.config import get_settings
from app.services.connectors.base import CompanyCandidate, Connector
from app.services.geo import haversine_m

FIELD_MASK = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.location", "places.types",
    "places.primaryType", "places.nationalPhoneNumber", "places.websiteUri", "places.googleMapsUri",
    "places.businessStatus", "places.addressComponents",
])

TYPE_TO_RUBRO = {
    "restaurant": "alimentacion", "cafe": "alimentacion", "bakery": "alimentacion", "meal_takeaway": "alimentacion",
    "bar": "alimentacion", "supermarket": "comercio", "store": "comercio", "clothing_store": "comercio",
    "hardware_store": "construccion", "electronics_store": "tecnologia", "car_repair": "automotriz",
    "car_dealer": "automotriz", "gas_station": "transporte_logistica", "moving_company": "transporte_logistica",
    "storage": "transporte_logistica", "hospital": "salud", "doctor": "salud", "dentist": "salud",
    "pharmacy": "salud", "physiotherapist": "salud", "lodging": "turismo", "hotel": "turismo",
    "travel_agency": "turismo", "bank": "finanzas", "insurance_agency": "finanzas", "accounting": "servicios_profesionales",
    "lawyer": "servicios_profesionales", "real_estate_agency": "construccion", "general_contractor": "construccion",
    "electrician": "construccion", "plumber": "construccion", "beauty_salon": "servicios_personales",
    "hair_care": "servicios_personales", "school": "educacion", "university": "educacion",
}

# Tipos de lugares que no son organizaciones productivas
EXCLUDED = {"park", "church", "place_of_worship", "transit_station", "bus_station", "locality", "route", "atm"}


class GooglePlacesConnector(Connector):
    name = "google_places"
    label = "Google Places API"
    description = "Establecimientos registrados en Google Maps (requiere API Key con facturación habilitada)."
    requires_key = True
    env_var = "GOOGLE_PLACES_API_KEY"
    docs_url = "https://developers.google.com/maps/documentation/places/web-service/nearby-search"

    def is_configured(self):
        return bool(get_settings().google_places_api_key)

    def search_area(self, lat, lon, radius_m):
        """Barrido completo del área con subdivisión adaptativa (quadtree).

        Nearby Search devuelve como máximo 20 lugares por solicitud. Se cubre el círculo con celdas
        cuadradas; cada celda saturada (20 resultados) se divide en 4 hasta que ninguna lo esté o se
        alcance el tamaño mínimo. El total de solicitudes se limita con GOOGLE_PLACES_MAX_REQUESTS.
        """
        s = get_settings()
        radius_m = min(radius_m, 50000)
        found: dict[str, dict] = {}
        stats = {"requests": 0, "saturated_min": 0, "capped": False}
        queue = [(lat, lon, float(radius_m))]  # (lat, lon, semilado en metros)
        with httpx.Client(timeout=30) as client:
            while queue:
                if stats["requests"] >= s.google_places_max_requests:
                    stats["capped"] = True
                    break
                batch, queue = queue[:8], queue[8:]
                budget = s.google_places_max_requests - stats["requests"]
                batch = batch[:budget]
                with ThreadPoolExecutor(max_workers=len(batch)) as ex:
                    results = list(ex.map(lambda c: self._nearby(client, s.google_places_api_key, *c), batch))
                stats["requests"] += len(batch)
                for (clat, clon, half), places in zip(batch, results):
                    for p in places:
                        found.setdefault(p["id"], p)
                    if len(places) >= MAX_PER_REQUEST:
                        if half / 2 < MIN_HALF_M:
                            stats["saturated_min"] += 1
                            continue
                        for child in _split(clat, clon, half):
                            if _square_hits_circle(child, lat, lon, radius_m):
                                queue.append(child)
        self.last_stats = stats
        out = []
        for p in found.values():
            loc = p.get("location") or {}
            if loc.get("latitude") is None or haversine_m(lat, lon, loc["latitude"], loc["longitude"]) > radius_m:
                continue
            c = self._candidate(p)
            if c:
                out.append(c)
        return out

    def run(self, lat, lon, radius_m):
        res = super().run(lat, lon, radius_m)
        st = getattr(self, "last_stats", None)
        if res.status == "ok" and st:
            res.message = f"{len(res.candidates)} registros · {st['requests']} solicitudes a Google"
            if st["capped"]:
                res.message += (" · BARRIDO INCOMPLETO: se alcanzó el tope GOOGLE_PLACES_MAX_REQUESTS; "
                                "aumente el tope o reduzca el radio")
            elif st["saturated_min"]:
                res.message += f" · {st['saturated_min']} celdas muy densas podrían tener más lugares"
            else:
                res.message += " · área cubierta completa"
        return res

    @staticmethod
    def _nearby(client: httpx.Client, key: str, lat: float, lon: float, half: float) -> list[dict]:
        r = client.post(
            "https://places.googleapis.com/v1/places:searchNearby",
            headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELD_MASK},
            json={"locationRestriction": {"circle": {"center": {"latitude": lat, "longitude": lon},
                                                     "radius": min(half * math.sqrt(2), 50000.0)}},
                  "maxResultCount": MAX_PER_REQUEST, "languageCode": "es", "rankPreference": "DISTANCE"},
        )
        if r.status_code >= 400:
            try:
                msg = r.json().get("error", {}).get("message", "")
            except ValueError:
                msg = ""
            raise ValueError(f"Google Places HTTP {r.status_code}: {msg[:200]}")
        return r.json().get("places", [])

    @staticmethod
    def _candidate(p: dict) -> CompanyCandidate | None:
        types = set(p.get("types") or [])
        if types & EXCLUDED or p.get("businessStatus") == "CLOSED_PERMANENTLY":
            return None
        rubro = next((TYPE_TO_RUBRO[t] for t in [p.get("primaryType"), *types] if t in TYPE_TO_RUBRO), "otros")
        comps = {t: c.get("longText") for c in p.get("addressComponents", []) for t in c.get("types", [])}
        loc = p.get("location") or {}
        return CompanyCandidate(
            source="google_places", external_id=p["id"], source_url=p.get("googleMapsUri"),
            name=(p.get("displayName") or {}).get("text", "").strip() or "Sin nombre",
            lat=loc.get("latitude"), lon=loc.get("longitude"), address=p.get("formattedAddress"),
            comuna=comps.get("administrative_area_level_3") or comps.get("locality"),
            region=comps.get("administrative_area_level_1"), phone=p.get("nationalPhoneNumber"),
            website=p.get("websiteUri"), rubro=rubro, activity=p.get("primaryType"), confidence=0.7,
            raw={"types": sorted(types), "businessStatus": p.get("businessStatus")},
        )


MAX_PER_REQUEST = 20
MIN_HALF_M = 25.0


def _deg(lat: float, dy_m: float, dx_m: float) -> tuple[float, float]:
    return dy_m / 111_320, dx_m / (111_320 * max(math.cos(math.radians(lat)), 0.01))


def _split(lat: float, lon: float, half: float) -> list[tuple[float, float, float]]:
    q = half / 2
    out = []
    for sy in (-1, 1):
        for sx in (-1, 1):
            dlat, dlon = _deg(lat, sy * q, sx * q)
            out.append((lat + dlat, lon + dlon, q))
    return out


def _square_hits_circle(cell: tuple[float, float, float], lat: float, lon: float, radius_m: float) -> bool:
    clat, clon, half = cell
    dy = (clat - lat) * 111_320
    dx = (clon - lon) * 111_320 * math.cos(math.radians(lat))
    ny = max(abs(dy) - half, 0.0)
    nx = max(abs(dx) - half, 0.0)
    return math.hypot(nx, ny) <= radius_m
