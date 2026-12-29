"""Arquitectura de conectores de información empresarial.

Cada conector devuelve candidatos con trazabilidad completa (fuente, URL, fechas, confianza).
Un conector que falla o no está configurado NO interrumpe la búsqueda: reporta su estado y la
plataforma continúa con las demás fuentes.
"""
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime

from app.core.config import get_settings


@dataclass
class CompanyCandidate:
    source: str
    external_id: str
    name: str
    source_url: str | None = None
    lat: float | None = None
    lon: float | None = None
    address: str | None = None
    comuna: str | None = None
    region: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    social_links: dict | None = None
    rubro: str = "otros"
    activity: str | None = None
    opening_hours: str | None = None
    legal_name: str | None = None
    rut: str | None = None
    size: str | None = None
    size_source: str | None = None
    workers: int | None = None
    source_updated_at: datetime | None = None
    confidence: float = 0.5
    tags: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)


@dataclass
class ConnectorResult:
    connector: str
    label: str
    status: str  # ok | error | no_configurado | omitido
    message: str = ""
    candidates: list[CompanyCandidate] = field(default_factory=list)
    elapsed_ms: int = 0

    def summary(self) -> dict:
        d = asdict(self)
        d.pop("candidates")
        d["count"] = len(self.candidates)
        return d


class Connector:
    name = "base"
    label = "Conector"
    description = ""
    requires_key = False
    docs_url = ""
    not_configured_message = "Requiere credenciales: ver documentación de configuración"

    def is_configured(self) -> bool:
        return True

    def search_area(self, lat: float, lon: float, radius_m: int) -> list[CompanyCandidate]:  # pragma: no cover
        raise NotImplementedError

    def run(self, lat: float, lon: float, radius_m: int) -> ConnectorResult:
        if not self.is_configured():
            return ConnectorResult(self.name, self.label, "no_configurado", self.not_configured_message)
        t0 = time.monotonic()
        try:
            cands = self.search_area(lat, lon, radius_m)
            message = f"{len(cands)} registros"
            if isinstance(cands, tuple):  # (candidatos, detalle de cobertura)
                cands, message = cands
            return ConnectorResult(self.name, self.label, "ok", message, cands,
                                   int((time.monotonic() - t0) * 1000))
        except Exception as e:  # noqa: BLE001 - se informa al usuario
            return ConnectorResult(self.name, self.label, "error", f"Fuente no disponible: {e}",
                                   elapsed_ms=int((time.monotonic() - t0) * 1000))

    def info(self) -> dict:
        return {"name": self.name, "label": self.label, "description": self.description,
                "requires_key": self.requires_key, "configured": self.is_configured(), "docs_url": self.docs_url,
                "env_var": getattr(self, "env_var", None)}


def http_headers() -> dict:
    s = get_settings()
    ua = s.http_user_agent + (f" contacto:{s.nominatim_email}" if s.nominatim_email else "")
    return {"User-Agent": ua, "Accept-Language": "es"}
