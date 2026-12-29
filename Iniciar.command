#!/bin/bash
# Territorio Conecta AI: doble clic para abrir la aplicación.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.docker/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
fin() { echo; echo "$1"; echo; read -r -p "Presiona Enter para cerrar esta ventana."; exit "${2:-1}"; }

command -v docker >/dev/null || fin "No se encontró Docker Desktop. Instálalo desde docker.com y vuelve a intentar."
if [ ! -f .env ]; then
  sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" \
      -e "s/^SECRET_KEY=.*/SECRET_KEY=$(openssl rand -hex 32)/" \
      -e "s/^ADMIN_PASSWORD=.*/ADMIN_PASSWORD=$(openssl rand -hex 8)/" .env.example > .env
  chmod 600 .env
fi
if ! docker info >/dev/null 2>&1; then
  echo "Abriendo Docker Desktop…"; open -a Docker
  for _ in $(seq 60); do docker info >/dev/null 2>&1 && break; sleep 3; done
  docker info >/dev/null 2>&1 || fin "Docker Desktop no terminó de abrir. Ábrelo a mano y repite el doble clic."
fi
echo "Iniciando la aplicación (la primera vez tarda varios minutos)…"
docker compose up -d --wait || fin "No se pudo iniciar. Revisa el detalle con: docker compose logs"
if ! docker compose exec -T backend test -f storage/mapa/mapa_local.db; then
  echo "Primera vez: descargando y armando el mapa de empresas de Chile (~500 MB, 10 a 20 minutos)…"
  caffeinate -i docker compose exec -T backend python -m app.mapa_local \
    || echo "AVISO: el mapa no se pudo construir. La app abrirá, pero sin empresas. Repite el doble clic para reintentar."
fi
PUERTO=$(grep -E '^FRONTEND_PORT=' .env | cut -d= -f2); URL="http://localhost:${PUERTO:-3000}"
open "$URL"
./Ver-acceso.command
fin "Listo: $URL
Para volver a ver el correo y copiar la contraseña: doble clic en Ver-acceso.command
La app sigue funcionando al cerrar esta ventana. Para apagarla: doble clic en Detener.command" 0
