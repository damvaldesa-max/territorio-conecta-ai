#!/bin/bash
# Vuelve a descargar OpenStreetMap y SII para actualizar el mapa de empresas (~500 MB).
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.docker/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
caffeinate -i docker compose exec -T backend python -m app.mapa_local
read -r -p "Presiona Enter para cerrar esta ventana."
