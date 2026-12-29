# Territorio Conecta AI

Plataforma web de **inteligencia territorial y vinculación académico-empresarial**. Identifica empresas reales en un territorio y las cruza con la información curricular de la institución para proponer vínculos concretos: carreras compatibles, semestres, asignaturas, asesorías, proyectos, prácticas y temas de título.

> Principio rector: **no se inventan datos**. Cada dato empresarial conserva fuente, URL, fecha de consulta, nivel de confianza y estado de verificación. Las inferencias de IA o de reglas se rotulan como tales y nunca se presentan como declaraciones de la empresa.

![Explorador territorial con empresas a 1 km de la Plaza de Armas de Santiago](docs/img/territorio-2.jpg)

![Panel de indicadores](docs/img/territorio-1.jpg)

## Módulos

| Módulo | Qué hace |
|---|---|
| Explorador territorial | Búsqueda por dirección, coordenadas, clic en el mapa, comuna o región, con radio de 1 a 30+ km. Las empresas aparecen solas desde un **mapa local de Chile** (OpenStreetMap + nóminas del SII), sin claves ni costo; Google Places es opcional. Deduplicación automática. |
| Empresas (CRM) | Ficha con procedencia por campo, contactos, interacciones, seguimientos, adjuntos y estado de vinculación. Registro manual con fuente obligatoria. Importación de la nómina oficial del SII. |
| Diagnóstico | Hallazgos por área en tres clasificaciones: *necesidad comprobada* (solo diagnóstico directo), *oportunidad inferida* y *pendiente de validación*. |
| Gestión curricular | Carga de PDF, DOCX, XLSX y CSV; extracción automática (reglas o IA), revisión y aprobación por administración; jerarquía Institución → Escuela → Carrera → Semestre → Asignatura → Unidad → RA → Competencia; búsqueda semántica con referencias a la fuente. |
| Compatibilidad | Puntaje ponderado y configurable con 5 factores visibles, justificación, evidencias y limitaciones. Distingue compatibilidad curricular de necesidad comprobada. |
| Propuestas | Oportunidades en categorías A–K por etapa formativa y prácticas profesionales, con objetivos, actividades, entregables, indicadores y aspectos por validar. |
| Banco de desafíos y proyectos | 8 estados, prioridad, responsable y observaciones. |
| Informes | PDF con portada y 9 secciones, con vista previa en la aplicación. |
| Dashboard | KPIs y gráficos con filtros por región, comuna, carrera, semestre, rubro y fechas. |
| Configuración | Estado de integraciones, pesos del motor, usuarios y roles, datos DEMO, token de automatización y auditoría. |

Roles: **Administrador**, **Coordinador**, **Docente** y **Lector** (la matriz de permisos está en `backend/app/core/security.py`).

## Inicio rápido

**En Mac: doble clic en `Iniciar.command`.** Abre Docker Desktop, crea `.env` con claves aleatorias si falta, levanta la aplicación, arma el mapa de empresas la primera vez (descarga unos 500 MB) y abre http://localhost:3000. `Detener.command` la apaga sin borrar datos y `Actualizar-mapa.command` renueva los datos públicos.

### Con la terminal

```bash
cp .env.example .env
```

1. Edite `.env`: como mínimo `POSTGRES_PASSWORD`, `SECRET_KEY` y `ADMIN_PASSWORD`.
2. Levante los servicios:

   ```bash
   docker compose up --build
   ```

3. La primera vez, arme el mapa de empresas (en otra terminal):

   ```bash
   docker compose exec backend python -m app.mapa_local
   ```

4. Abra http://localhost:3000 e ingrese con `ADMIN_EMAIL` / `ADMIN_PASSWORD` (en Mac, doble clic en `Ver-acceso.command` muestra el correo y copia la contraseña).

Para ejecutar sin Docker, siga [docs/INSTALACION.md](docs/INSTALACION.md).

## Integraciones y credenciales

| Integración | ¿Requiere credencial? | Variable | Sin credencial |
|---|---|---|---|
| Mapa local de Chile (OpenStreetMap + SII) | No | `SII_MAX_RESULTS`, `SII_MAX_COMUNA` | Se arma con `python -m app.mapa_local`; ver [docs/FUENTES.md](docs/FUENTES.md) |
| Nominatim (geocodificación) | No (se recomienda correo de contacto) | `NOMINATIM_EMAIL` | Funciona |
| Google Places | **Sí** | `GOOGLE_PLACES_API_KEY` | Conector «no configurado»; el resto funciona |
| Claude (IA generativa) | **Sí** | `ANTHROPIC_API_KEY` | Motores basados en reglas |
| Embeddings semánticos | Opcional | `EMBEDDINGS_PROVIDER`, `VOYAGE_API_KEY` / `OPENAI_API_KEY` | Modo léxico local |
| Webhooks (n8n / Make) | Opcional | `WEBHOOK_URL`, `WEBHOOK_SECRET` | Sin eventos salientes |
| Carga manual de nómina SII (complementaria) | No | — | — |

Las claves solo se leen en el backend: el frontend nunca las recibe.

## Documentación

- [docs/INSTALACION.md](docs/INSTALACION.md): instalación con Docker, ejecución local sin Docker y despliegue a producción.
- [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md): componentes, modelo de datos, motor de compatibilidad, decisiones y riesgos.
- [docs/FUENTES.md](docs/FUENTES.md): conectores, trazabilidad, términos de uso y limitaciones.
- [docs/AUTOMATIZACIONES.md](docs/AUTOMATIZACIONES.md): integración opcional con n8n o Make.

## Pruebas

```bash
cd backend && .venv/bin/pytest -q
```

```bash
cd frontend && npm run typecheck && npm run build
```
