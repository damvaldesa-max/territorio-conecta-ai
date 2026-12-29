"""Registro de operaciones (auditoría) y emisión opcional de eventos a n8n/Make vía webhook."""
import hashlib
import hmac
import json
import logging
import threading

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AuditLog

log = logging.getLogger("eventos")

EVENT_TYPES = [
    "busqueda.completada", "empresa.creada", "empresa.actualizada", "documento.procesado",
    "documento.aprobado", "analisis.completado", "oportunidad.generada", "desafio.creado",
    "desafio.estado_cambiado", "informe.generado", "seguimiento.programado",
]


def audit(db: Session, user_id: int | None, action: str, entity: str, entity_id=None, detail: dict | None = None,
          emit: bool = True) -> None:
    db.add(AuditLog(user_id=user_id, action=action, entity=entity,
                    entity_id=str(entity_id) if entity_id is not None else None, detail=detail))
    log.info("%s %s:%s", action, entity, entity_id)
    if emit and action in EVENT_TYPES:
        emit_webhook(action, {"entity": entity, "id": entity_id, **(detail or {})})


def emit_webhook(event: str, payload: dict) -> None:
    """Envía el evento si WEBHOOK_URL está configurado. Nunca bloquea ni rompe la operación principal."""
    s = get_settings()
    if not s.webhook_url:
        return
    body = json.dumps({"evento": event, "datos": payload}, ensure_ascii=False, default=str).encode()
    headers = {"Content-Type": "application/json", "X-TCA-Event": event}
    if s.webhook_secret:
        headers["X-TCA-Signature"] = hmac.new(s.webhook_secret.encode(), body, hashlib.sha256).hexdigest()

    def _send():
        try:
            httpx.post(s.webhook_url, content=body, headers=headers, timeout=10)
        except httpx.HTTPError as e:  # pragma: no cover - red
            log.warning("No se pudo enviar webhook %s: %s", event, e)

    threading.Thread(target=_send, daemon=True).start()
