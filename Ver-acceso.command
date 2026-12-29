#!/bin/bash
# Muestra el correo de administración y copia la contraseña al portapapeles.
cd "$(dirname "$0")" || exit 1
valor() { grep -E "^$1=" .env 2>/dev/null | head -1 | cut -d= -f2-; }
CORREO=$(valor ADMIN_EMAIL); CLAVE=$(valor ADMIN_PASSWORD)
if [ -z "$CORREO" ] || [ -z "$CLAVE" ]; then
  echo "No hay credenciales en .env. Haz doble clic primero en Iniciar.command."; exit 1
fi
printf '%s' "$CLAVE" | pbcopy
echo
echo "  Correo:      $CORREO"
echo "  Contraseña:  ya está copiada; pégala con Cmd + V"
echo
echo "Si cambiaste la contraseña dentro de la app, usa la nueva: esta es la inicial."
