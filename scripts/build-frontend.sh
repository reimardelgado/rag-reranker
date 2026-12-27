#!/usr/bin/env bash
# Compila el chat incrustable (widget/) y, si existe, el panel de administración (admin/).
# Uso, desde cualquier carpeta:  bash scripts/build-frontend.sh
# Ejecuta "npm ci" y "npm run build" en cada proyecto y se detiene en el primer error.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

fail() {
  echo "" >&2
  echo "Error: $1" >&2
  exit 1
}

if ! command -v npm >/dev/null 2>&1; then
  fail "no se encontró npm. Instala Node.js 20.19 o posterior (o 22.12 o posterior) y vuelve a intentarlo."
fi

build_project() {
  local dir="$1" label="$2"
  echo ""
  echo "==> $label ($dir/)"
  [ -f "$ROOT/$dir/package.json" ] || fail "no existe $dir/package.json en $ROOT."
  echo "--> npm ci"
  (cd "$ROOT/$dir" && npm ci) || fail "falló 'npm ci' en $dir/. Revisa los mensajes de arriba (conexión a internet, versión de Node.js)."
  echo "--> npm run build"
  (cd "$ROOT/$dir" && npm run build) || fail "falló 'npm run build' en $dir/. Revisa los mensajes de arriba."
  [ -f "$ROOT/$dir/dist/index.html" ] || fail "la compilación de $dir/ terminó sin crear $dir/dist/index.html."
  echo "OK: $dir/dist"
}

echo "Node.js $(node -v), npm $(npm -v)"
build_project "widget" "Chat incrustable"

if [ -f "$ROOT/admin/package.json" ]; then
  build_project "admin" "Panel de administración"
else
  echo ""
  echo "Aviso: no existe admin/package.json; se omite el panel de administración."
fi

echo ""
echo "Listo."
