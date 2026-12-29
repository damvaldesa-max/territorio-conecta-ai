# Instalación y despliegue

## 1. Con Docker (recomendado)

Requisitos: Docker Desktop (macOS/Windows) o Docker Engine con el plugin Compose (Linux).

```bash
cp .env.example .env
```

Edite `.env` (como mínimo `POSTGRES_PASSWORD`, `SECRET_KEY` y `ADMIN_PASSWORD`) y luego:

```bash
docker compose up --build
```

Servicios que se levantan:

| Servicio | Puerto | Descripción |
|---|---|---|
| `db` | interno | PostgreSQL 16 + PostGIS + pgvector |
| `backend` | 8000 | FastAPI. Al iniciar ejecuta `alembic upgrade head` y crea el administrador. Documentación de la API en `/docs`. |
| `frontend` | 3000 | Next.js. Reenvía `/api/*` al backend. |

- **Currículo demostrativo:** con `SEED_DEMO=1` en `.env`, o desde *Configuración → Datos y automatizaciones*. Son 3 carreras rotuladas **[DEMO]** y no se crean empresas.
- **Puertos ocupados:** si el 8000 o el 3000 ya están en uso, cambie `BACKEND_PORT` o `FRONTEND_PORT` en `.env`.
- **Apple Silicon:** la imagen de base de datos usa PostgreSQL 16, porque `postgres:17` (Debian) falla en `initdb` con «Segmentation fault» en algunas versiones de Docker Desktop.
- **Logs:** `docker compose logs -f backend`. Los logs se emiten en formato JSON.
- **Respaldo:** los volúmenes `pgdata` (base de datos) y `storage` (documentos, adjuntos e informes) contienen todos los datos.

## 2. Sin Docker (desarrollo)

Este modo usa SQLite como respaldo, sin PostGIS ni pgvector: la búsqueda semántica y la geográfica se calculan en Python. Sirve para desarrollo y pruebas, no para producción.

### Backend

Requiere Python 3.11 o superior.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/alembic upgrade head
```

```bash
ADMIN_PASSWORD='su-clave' SEED_DEMO=1 .venv/bin/python -m app.seed
```

```bash
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### Frontend

Requiere Node 20 o superior.

```bash
cd frontend
npm install
npm run dev
```

Abra http://localhost:3000. Si el backend no corre en `localhost:8000`, defina `BACKEND_URL`.

## 3. Producción

1. Use PostgreSQL administrado con las extensiones `postgis` y `vector` (por ejemplo, RDS, Cloud SQL o Azure Flexible Server), o la imagen `db/` de este repositorio.
2. Defina `SECRET_KEY` (al menos 32 caracteres aleatorios), `ENVIRONMENT=production`, un `ADMIN_PASSWORD` robusto y `CORS_ORIGINS` con el dominio real.
3. Publique solo el frontend tras un proxy TLS (Nginx, Traefik, Caddy o el balanceador de la nube). El backend puede quedar en red privada, porque el frontend le reenvía `/api`.
4. **Importante:** `BACKEND_URL` se fija al *construir* la imagen del frontend (argumento de build), porque Next.js compila las reglas de reescritura.
5. Respalde a diario la base de datos y el volumen `storage`.
6. Programe la actualización mensual del mapa: `docker compose exec backend python -m app.mapa_local`.
7. Rote las claves API periódicamente y guárdelas en un gestor de secretos, no en el repositorio.

## 4. Pruebas contra PostgreSQL

Cree una base desechable y ejecute la suite dentro del contenedor:

```bash
docker compose exec db psql -U territorio -c "CREATE DATABASE tca_test"
```

```bash
docker compose run --rm --no-deps -e TEST_DATABASE_URL=postgresql+psycopg://territorio:<clave>@db:5432/tca_test backend python -m pytest -q
```

## 5. Migraciones

```bash
cd backend && .venv/bin/alembic revision --autogenerate -m "descripcion"
```

```bash
cd backend && .venv/bin/alembic upgrade head
```

La migración `0002` solo se aplica en PostgreSQL: agrega la columna geográfica generada, el índice GiST y los índices HNSW de pgvector.
