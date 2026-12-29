# Fuentes de información

Cada fuente se registra con: nombre, URL de origen, fecha de consulta, fecha de última actualización en la fuente (cuando existe), nivel de confianza y estado de verificación.

## Mapa local de Chile (fuente principal)

`python -m app.mapa_local` descarga datos públicos y arma `storage/mapa/mapa_local.db`. Las búsquedas consultan ese archivo: no requieren claves, no tienen costo y no dependen de servidores saturados.

| Dato | Origen | Aporta |
|---|---|---|
| OpenStreetMap | [Geofabrik, Chile](https://download.geofabrik.de/south-america/chile.html) (licencia ODbL, © colaboradores de OpenStreetMap) | Locales y organizaciones con nombre, límites comunales, calles y numeraciones |
| Nómina de empresas, último año | [SII](https://www.sii.cl/sobre_el_sii/nominapersonasjuridicas.html) | RUT, razón social, tramo de ventas (tamaño), trabajadores, rubro |
| Nómina de direcciones vigentes | SII (misma página) | Casa matriz y sucursales |

**Cómo se ubica una empresa del SII.** Se busca su dirección en OpenStreetMap dentro de la misma comuna. Cada ficha indica la precisión:

- **Exacta:** existe esa numeración en esa calle.
- **Estimada por numeración:** se interpola entre dos números vecinos de la misma calle. Al ocultar 4.000 direcciones conocidas y volver a estimarlas, el error mediano fue de 20 m y el 90 % quedó a menos de 57 m.
- **Centro de la calle:** solo en calles de menos de 500 m.
- **Solo comuna:** no se pudo ubicar. No recibe un punto en el mapa y se lista aparte.

**Qué no incluye:** personas naturales con giro (el SII no las publica), empresas sin ventas ni trabajadores informados (se cuentan, pero se omiten) y locales que nadie registró en OpenStreetMap. La dirección es la declarada al SII: puede ser la del contador o la de la casa matriz. El nombre de fantasía del SII no se publica, de modo que un mismo negocio puede aparecer dos veces: con su nombre comercial (OpenStreetMap) y con su razón social (SII).

**Topes por búsqueda:** `SII_MAX_RESULTS` (5.000; si hay más, las de mayor tamaño en el radio) y `SII_MAX_COMUNA` (1.000 de mayor tamaño sin ubicación exacta). Si se alcanzan, la aplicación lo informa.

**Respaldo:** sin mapa local, OpenStreetMap se consulta en los servidores públicos de `OVERPASS_URL`, que suelen estar saturados o bloquear redes. Los errores se muestran tal cual.

## Nominatim

Se usa para geocodificar direcciones, comunas y regiones. La política de uso pide como máximo 1 solicitud por segundo (la aplicación la respeta), un User-Agent identificable y un correo de contacto (`NOMINATIM_EMAIL`).

## Google Places API (New): opcional

Requiere `GOOGLE_PLACES_API_KEY`. Para obtenerla:

1. Cree un proyecto en Google Cloud.
2. Habilite *Places API (New)*.
3. Cree una clave restringida a esa API y a la IP del servidor.

**Barrido completo del área.** La API devuelve como máximo 20 lugares por consulta. Por eso la aplicación cubre el círculo con celdas: cada celda que devuelve 20 resultados (saturada) se divide en 4 y se vuelve a consultar, hasta que ninguna esté saturada. Así se obtiene todo lo que Google tiene registrado en el área, no solo los 20 más cercanos. El estado de la fuente informa cuántas solicitudes se hicieron y si el barrido quedó completo.

**Costo:** en una zona urbana densa se necesitan unas 150 solicitudes por km². `GOOGLE_PLACES_MAX_REQUESTS` (500 por defecto) limita el gasto por búsqueda. Si se alcanza el tope, la búsqueda se marca como **incompleta**. Revise la tabla de precios vigente de Google Maps Platform y fije un presupuesto con alertas en Google Cloud.

La aplicación guarda el `place_id` de cada lugar como identificador. Los términos de Google limitan el almacenamiento prolongado de contenido de Places: se recomienda refrescar periódicamente y no exportar masivamente esos datos. **No se raspa Google Maps**: se usa solo la API oficial.

## Sitio web oficial

Se consulta solo la página de inicio declarada por la empresa, respetando `robots.txt`. Se detectan HTTPS, adaptación móvil, comercio electrónico, formularios de contacto y redes sociales enlazadas. Estos hallazgos son **observaciones públicas**, no necesidades declaradas.

## SII: carga manual de la nómina (complementaria)

Archivo oficial descargable desde la [página de la nómina del SII](https://www.sii.cl/sobre_el_sii/nominapersonasjuridicas.html). Las empresas ya llegan desde el mapa local; esta carga solo sirve para complementar empresas existentes con otro archivo. Se hace en *Empresas → Nómina SII* y aporta RUT, razón social, actividad, tramo de ventas (que define el tamaño) y número de trabajadores.

- **Coincidencia:** por RUT, o por razón social normalizada dentro de la misma comuna con similitud ≥ 0,9.
- **No crea empresas nuevas.**

| Tramo de ventas | Tamaño asignado |
|---|---|
| 1 | Desconocido (sin información) |
| 2–4 | Micro |
| 5–7 | Pequeña |
| 8–9 | Mediana |
| 10 o más | Grande |

## Registro manual

Exige declarar la fuente (por ejemplo, «reunión con gerencia, 10-03-2026»). Los campos manuales tienen prioridad y ningún conector los sobrescribe.

## Datos demostrativos

Solo existe un currículo DEMO (3 carreras rotuladas «[DEMO]»). **No existen empresas demostrativas**: toda empresa proviene de una fuente real o de un registro manual.
