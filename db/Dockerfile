# PostgreSQL 16 (Debian bookworm, multi-arquitectura) + pgvector + PostGIS 3
# Nota: postgres:17 (Debian) falla con «Segmentation fault» en initdb en algunas versiones de Docker Desktop
# para Apple Silicon; la versión 16 funciona en ambas arquitecturas.
FROM postgres:16-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-16-pgvector postgresql-16-postgis-3 \
 && rm -rf /var/lib/apt/lists/*
