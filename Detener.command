#!/bin/bash
# Apaga la aplicación. No borra datos.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.docker/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
docker compose stop && echo "Aplicación detenida. Tus datos se conservan."
