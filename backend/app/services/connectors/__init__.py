from app.services.connectors.base import Connector
from app.services.connectors.google_places import GooglePlacesConnector
from app.services.connectors.mapa_local import SiiMapConnector
from app.services.connectors.osm import OverpassConnector

AREA_CONNECTORS: list[Connector] = [OverpassConnector(), SiiMapConnector(), GooglePlacesConnector()]


def connectors_info() -> list[dict]:
    extra = [
        {"name": "nominatim", "label": "Nominatim (OpenStreetMap)", "requires_key": False, "configured": True,
         "description": "Geocodificación de direcciones, comunas y regiones.",
         "docs_url": "https://nominatim.org/release-docs/latest/api/Search/"},
        {"name": "sitio_web", "label": "Sitio web oficial", "requires_key": False, "configured": True,
         "description": "Consulta la página de inicio declarada por la empresa (respeta robots.txt).",
         "docs_url": ""},
    ]
    return [c.info() for c in AREA_CONNECTORS] + extra
