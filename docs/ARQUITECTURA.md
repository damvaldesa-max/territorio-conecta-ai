# Arquitectura

```
Navegador ──► Frontend Next.js (React, Tailwind, Leaflet, Recharts)
                 │  /api/* (rewrite; sin claves en el cliente)
                 ▼
             Backend FastAPI (Pydantic, SQLAlchemy, Alembic)
              ├─ Conectores: Mapa local (OSM + SII) · Nominatim · Google Places · Sitio web · Nómina SII
              ├─ Curricular: PyMuPDF · python-docx · openpyxl · parser por reglas | Claude (opcional)
              ├─ Embeddings: local léxico | Voyage | OpenAI
              ├─ Motores: diagnóstico · compatibilidad · oportunidades · informes PDF (ReportLab)
              └─ Eventos: auditoría + webhooks HMAC (n8n/Make opcional)
                 ▼
             PostgreSQL 16 + PostGIS (geografía) + pgvector (búsqueda semántica)
```

## Código

| Ruta | Contenido |
|---|---|
| `backend/app/models` | Modelo de datos completo: empresas, fuentes, búsquedas, currículo, análisis, desafíos, CRM, informes y auditoría. |
| `backend/app/services/connectors` | Un conector por fuente, con estado explícito por búsqueda: `ok`, `error`, `no_configurado` o `sin_resultados`. |
| `backend/app/services/companies.py` | Consolidación y deduplicación. Procedencia por campo; los datos manuales nunca se sobrescriben. |
| `backend/app/services/curriculum` | Extracción, parser, ingesta, aprobación e índice semántico. |
| `backend/app/services/diagnosis.py` | Reglas R01–R08 y reglas sectoriales, más IA opcional. |
| `backend/app/services/matching.py` | Motor de compatibilidad. |
| `backend/app/services/opportunities.py` | Generador de propuestas (categorías A–K) y prácticas. |
| `backend/app/services/reports/pdf.py` | Informe PDF. |
| `frontend/src/app/(app)` | Las 10 vistas del menú. |
| `frontend/src/components/company` | Panel de empresa: Ficha, Diagnóstico, Compatibilidad, Propuestas y CRM. |

## Trazabilidad de datos

- `company_sources`: una fila por fuente y registro externo, con URL, `retrieved_at`, `source_updated_at`, confianza y datos crudos.
- `companies.field_provenance`: para cada campo, la fuente, la URL y la fecha de la que proviene.
- `verification_status`: *no verificada*, *parcialmente verificada* (dos o más fuentes) o *verificada* (confirmación humana).
- **Tamaño:** solo se asigna con evidencia oficial (tramo de ventas en la nómina del SII) o con un registro manual que declare su fuente. En cualquier otro caso queda **«Tamaño desconocido»**.

## Motor de compatibilidad

`puntaje = 100 × Σ(pesoᵢ × valorᵢ) / Σ pesos`, donde cada `valorᵢ` va de 0 a 1:

| Factor | Peso por defecto | Cálculo |
|---|---|---|
| Relación rubro–carrera | 0,25 | Matriz de afinidad sector × área disciplinar (`taxonomy.SECTOR_AREA_AFFINITY`). |
| Competencias vs. necesidades | 0,25 | Similitud entre los hallazgos del diagnóstico y las competencias de la carrera. Pondera más una necesidad comprobada que una inferida. |
| Resultados de aprendizaje vs. proyectos | 0,20 | Similitud entre los RA y el perfil de la empresa. |
| Preparación curricular | 0,15 | Cobertura de asignaturas relacionadas y su ubicación en la malla. |
| Viabilidad | 0,15 | Disponibilidad de contacto, distancia, verificación y datos suficientes. |

- **Niveles:** alta ≥70, media ≥45, baja <45.
- Los pesos se configuran en *Configuración → Ponderación*.
- Cada análisis guarda los factores, la justificación, las evidencias y las limitaciones.
- `need_verified` solo es verdadero si existe un hallazgo de *diagnóstico directo*.

## Decisiones

- **SQLite como respaldo para desarrollo y pruebas:** permite trabajar sin Docker. El tipo `EmbeddingVector` usa pgvector en PostgreSQL y JSON en SQLite.
- **La IA es opcional en todos los flujos:** sin clave se usan las reglas, y la interfaz indica qué método se usó.
- **Sin respaldo silencioso entre proveedores de embeddings:** mezclar espacios vectoriales distintos rompería la búsqueda. Al cambiar de proveedor, use «reindexar».
- **No se raspan Google Maps ni redes sociales:** se respetan sus términos. Solo se consulta la página de inicio declarada por la empresa y se respeta `robots.txt`.
- **Las empresas del SII aparecen automáticamente** en cada búsqueda. Solo se ubican en el mapa si su dirección declarada coincide con la numeración o la calle de OpenStreetMap; si no, quedan marcadas «ubicación aproximada (comuna)» y no se les asigna ningún punto. Dos empresas con RUT distinto nunca se fusionan.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Servidores públicos de Overpass saturados o bloqueados | Las búsquedas usan el mapa local; Overpass queda como respaldo si el mapa no se ha armado. |
| Cobertura desigual de OSM en algunas comunas | Se suma el SII y, para lo que no se puede ubicar, la lista de la comuna; Google Places opcional. |
| Extracción curricular imperfecta en PDF escaneados | Revisión obligatoria antes de aprobar, JSON editable y advertencias del parser. El OCR no está incluido. |
| Embeddings léxicos sin sinónimos | Advertencia en Configuración; opción de Voyage u OpenAI. |
| Inferencias de IA tomadas como hechos | Clasificación explícita, rótulo «IA» y texto de limitaciones en análisis e informes. |
