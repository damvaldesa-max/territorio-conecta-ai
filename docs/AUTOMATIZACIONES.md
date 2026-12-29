# Automatizaciones (n8n / Make): opcional

El MVP no depende de herramientas externas. Para automatizar se ofrecen dos mecanismos:

1. **API REST con token de servicio.**
2. **Webhooks salientes firmados.**

## 1. Token de servicio

Genérelo en *Configuración → Datos y automatizaciones → Generar token de servicio* o con `POST /api/automations/token?name=n8n` (solo administradores). Se crea un usuario de servicio con rol coordinador y un token válido por `AUTOMATION_TOKEN_DAYS` días (365 por defecto).

En n8n, configure una credencial *Header Auth* con el encabezado `Authorization` y el valor `Bearer <token>`.

### Endpoints útiles

| Método y ruta | Uso |
|---|---|
| `POST /api/search` | Nueva búsqueda territorial (`{"address": "...", "radius_km": 5}`); acepta `schedule` como etiqueta, por ejemplo `"semanal"`. |
| `GET /api/automations/scheduled-searches` | Búsquedas marcadas con programación. |
| `POST /api/automations/searches/{id}/rerun` | Repite una búsqueda (detecta empresas nuevas). |
| `POST /api/automations/companies/refresh-websites?limit=20&older_than_days=30` | Refresca la información de sitios web. |
| `POST /api/companies/{id}/pipeline` | Diagnóstico → compatibilidad → propuestas. |
| `GET /api/automations/followups/due?days=7` | Seguimientos próximos o vencidos (para recordatorios por correo). |
| `GET /api/automations/events` | Catálogo de eventos. |

La documentación interactiva completa está en `http://localhost:8000/docs`.

**Ejemplo de flujo semanal:** *Cron (lunes 8:00)* → `GET scheduled-searches` → para cada búsqueda, `POST rerun` → si `new > 0`, enviar un correo al coordinador.

## 2. Webhooks salientes

Defina `WEBHOOK_URL` (por ejemplo, un nodo *Webhook* de n8n) y, opcionalmente, `WEBHOOK_SECRET`. Cada evento se envía como `POST` JSON:

```json
{"evento": "desafio.estado_cambiado", "datos": {"entity": "desafio", "id": 12, "de": "detectado", "a": "aprobado"}}
```

El encabezado `X-TCA-Event` contiene el nombre del evento. Con secreto configurado, el encabezado `X-TCA-Signature` contiene el HMAC-SHA256 en hexadecimal del cuerpo. Verifíquelo en el receptor antes de procesar. El envío es asíncrono y un error del receptor no afecta a la aplicación.
