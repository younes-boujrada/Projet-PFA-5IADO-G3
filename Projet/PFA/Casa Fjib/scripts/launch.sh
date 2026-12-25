#!/usr/bin/env bash
# One-click launcher for Casa Fjib on macOS / Linux.
# Usage: ./start.sh [--no-browser] [--backend-port=8000] [--frontend-port=5173]
# Env:   BACKEND_PORT=8000 FRONTEND_PORT=5173
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
NO_BROWSER=0

for arg in "$@"; do
  case "$arg" in
    --no-browser|-NoBrowser) NO_BROWSER=1 ;;
    --backend-port=*) BACKEND_PORT="${arg#*=}" ;;
    --frontend-port=*) FRONTEND_PORT="${arg#*=}" ;;
    -h|--help)
      echo "Usage: ./start.sh [--no-browser] [--backend-port=8000] [--frontend-port=5173]"
      exit 0
      ;;
    *) echo "Option inconnue : $arg" >&2; exit 2 ;;
  esac
done

say()  { printf '\n== %s ==\n' "$1"; }
ok()   { printf '  [OK] %s\n' "$1"; }
warn() { printf '  [!] %s\n' "$1"; }
fail() { printf '\n[ERREUR] %s\n' "$1" >&2; exit 1; }

for pair in "BACKEND_PORT:$BACKEND_PORT" "FRONTEND_PORT:$FRONTEND_PORT"; do
  name="${pair%%:*}"
  value="${pair#*:}"
  case "$value" in
    ''|*[!0-9]*) fail "$name invalide : '$value' (nombre entre 1 et 65535 attendu)." ;;
  esac
  if [ "$value" -lt 1 ] || [ "$value" -gt 65535 ]; then
    fail "$name invalide : '$value' (nombre entre 1 et 65535 attendu)."
  fi
done

find_python() {
  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
        echo "$candidate"
        return 0
      fi
    fi
  done
  return 1
}

# --- 1. Node.js check first (fail fast before any long Python install) ------
command -v node >/dev/null 2>&1 || fail "Node.js 18+ introuvable. Installez la version LTS depuis https://nodejs.org/ puis relancez ./start.sh."
command -v npm >/dev/null 2>&1 || fail "npm introuvable. Reinstallez Node.js 18+ depuis https://nodejs.org/."
NODE_MAJOR="$(node -p "process.versions.node.split('.')[0]")"
if [ "$NODE_MAJOR" -lt 18 ]; then
  fail "Node.js $(node -v) detecte ; Node.js 18+ requis. Installez la version LTS depuis https://nodejs.org/."
fi
ok "Node.js $(node -v)"

# --- 2. Python environment + backend dependencies ---------------------------
VENV_DIR="$ROOT/.venv"
VENV_PY="$VENV_DIR/bin/python"
if [ ! -x "$VENV_PY" ]; then
  SYS_PY="$(find_python)" || fail "Python 3.11+ introuvable. Installez Python 3.12 (https://www.python.org/downloads/) puis relancez ./start.sh."
  say "Creation de l'environnement Python (.venv)"
  "$SYS_PY" -m venv "$VENV_DIR" || fail "Impossible de creer .venv. Sur macOS : xcode-select --install fournit python3."
  ok "Environnement Python cree."
fi

sha256_file() {
  "$1" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$2"
}

REQ_FILE="$ROOT/backend/requirements.txt"
REQ_HASH="$(sha256_file "$VENV_PY" "$REQ_FILE")"
REQ_MARKER="$VENV_DIR/.casafjib-requirements.sha256"
REQ_CURRENT=""
if [ -f "$REQ_MARKER" ]; then REQ_CURRENT="$(tr -d '[:space:]' < "$REQ_MARKER")"; fi
if [ "$REQ_CURRENT" != "$REQ_HASH" ]; then
  say "Installation des dependances Python (peut prendre plusieurs minutes au premier lancement)"
  "$VENV_PY" -m pip install --disable-pip-version-check --upgrade pip || fail "Echec de la mise a jour de pip. Verifiez la connexion Internet."
  "$VENV_PY" -m pip install --disable-pip-version-check -r "$REQ_FILE" || fail "Echec de pip install. Verifiez la connexion Internet, puis relancez ./start.sh."
  printf '%s\n' "$REQ_HASH" > "$REQ_MARKER"
  ok "Dependances Python pretes."
else
  ok "Dependances Python deja installees."
fi

# --- 3. .env (optional API keys) -------------------------------------------
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  ok "Fichier .env cree depuis .env.example (cles API optionnelles)."
fi

# --- 4. Frontend dependencies ----------------------------------------------
FRONTEND_DIR="$ROOT/frontend"
LOCK_FILE="$FRONTEND_DIR/package-lock.json"
LOCK_HASH="$(sha256_file "$VENV_PY" "$LOCK_FILE")"
NM_DIR="$FRONTEND_DIR/node_modules"
NM_MARKER="$NM_DIR/.casafjib-package-lock.sha256"
NM_CURRENT=""
if [ -f "$NM_MARKER" ]; then NM_CURRENT="$(tr -d '[:space:]' < "$NM_MARKER")"; fi
if [ ! -d "$NM_DIR" ] || [ "$NM_CURRENT" != "$LOCK_HASH" ]; then
  say "Installation des dependances frontend (npm ci)"
  ( cd "$FRONTEND_DIR" && npm ci --no-audit --no-fund ) || fail "Echec de npm ci. Verifiez la connexion Internet, puis relancez ./start.sh."
  LOCK_HASH="$(sha256_file "$VENV_PY" "$LOCK_FILE")"
  printf '%s\n' "$LOCK_HASH" > "$NM_MARKER"
  ok "Dependances frontend pretes."
else
  ok "Dependances frontend deja installees."
fi

# --- 5. Helpers -------------------------------------------------------------
http_ok() {
  local url="$1" timeout="${2:-2}"
  if command -v curl >/dev/null 2>&1; then
    curl -fsS --max-time "$timeout" "$url" >/dev/null 2>&1
  else
    "$VENV_PY" - "$url" "$timeout" >/dev/null 2>&1 <<'PY'
import sys, urllib.request
try:
    urllib.request.urlopen(sys.argv[1], timeout=float(sys.argv[2])).read()
except Exception:
    sys.exit(1)
PY
  fi
}

backend_healthy() {
  http_ok "http://127.0.0.1:$BACKEND_PORT/health" 2
}

frontend_casafjib() {
  local port="$1" body=""
  if command -v curl >/dev/null 2>&1; then
    body="$(curl -fsS --max-time 2 "http://localhost:$port/" 2>/dev/null || true)"
  else
    body="$("$VENV_PY" - "http://localhost:$port/" <<'PY' 2>/dev/null || true
import sys, urllib.request
try:
    print(urllib.request.urlopen(sys.argv[1], timeout=2).read().decode("utf-8", "replace"))
except Exception:
    pass
PY
)"
  fi
  case "$body" in
    *"Casa Fjib"*) return 0 ;;
    *) return 1 ;;
  esac
}

port_listening() {
  "$VENV_PY" - "$1" >/dev/null 2>&1 <<'PY'
import socket, sys
port = int(sys.argv[1])
for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
    try:
        s = socket.socket(family, socket.SOCK_STREAM)
        s.settimeout(0.3)
        try:
            if s.connect_ex((host, port)) == 0:
                sys.exit(0)
        finally:
            s.close()
    except OSError:
        pass
sys.exit(1)
PY
}

show_log_tail() {
  if [ -f "$1" ]; then
    printf -- '--- dernieres lignes de %s ---\n' "$1" >&2
    tail -n 25 "$1" >&2 || true
    printf -- '---\n' >&2
  fi
}

# --- 6. Start servers and wait until both answer ---------------------------
LOG_DIR="$ROOT/logs"
mkdir -p "$LOG_DIR"
BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  trap - EXIT INT TERM
  if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi
  wait 2>/dev/null || true
  if [ -n "$BACKEND_PID$FRONTEND_PID" ]; then
    printf '\nServeurs arretes.\n'
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

BACKEND_EXISTING=0
if backend_healthy; then
  ok "Backend deja en cours sur http://127.0.0.1:$BACKEND_PORT (reutilise)."
  BACKEND_EXISTING=1
elif port_listening "$BACKEND_PORT"; then
  fail "Le port $BACKEND_PORT est deja utilise par un autre programme. Relancez avec : BACKEND_PORT=8010 ./start.sh"
fi

FRONT_EXISTING=0
if frontend_casafjib "$FRONTEND_PORT"; then
  ok "Frontend deja en cours sur http://localhost:$FRONTEND_PORT (reutilise)."
  FRONT_EXISTING=1
elif port_listening "$FRONTEND_PORT"; then
  preferred="$FRONTEND_PORT"
  p=$((preferred + 1))
  while [ "$p" -lt $((preferred + 20)) ]; do
    if ! port_listening "$p"; then
      FRONTEND_PORT="$p"
      break
    fi
    p=$((p + 1))
  done
  if [ "$FRONTEND_PORT" = "$preferred" ]; then
    fail "Les ports $preferred a $((preferred + 19)) sont occupes. Fermez un programme ou relancez avec FRONTEND_PORT=5180 ./start.sh"
  fi
  warn "Port $preferred occupe par un autre programme : utilisation du port $FRONTEND_PORT."
fi

if [ "$BACKEND_EXISTING" -eq 0 ]; then
  rm -f "$LOG_DIR/backend.log"
  say "Demarrage du backend (port $BACKEND_PORT)"
  ( cd "$ROOT" && exec "$VENV_PY" -m uvicorn backend.main:app --port "$BACKEND_PORT" ) > "$LOG_DIR/backend.log" 2>&1 &
  BACKEND_PID=$!
  i=0
  while [ "$i" -lt 240 ]; do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then break; fi
    if backend_healthy; then break; fi
    sleep 0.5
    i=$((i + 1))
  done
  if ! backend_healthy; then
    show_log_tail "$LOG_DIR/backend.log"
    fail "Le backend n'a pas demarre sur http://127.0.0.1:$BACKEND_PORT. Voir $LOG_DIR/backend.log."
  fi
  ok "Backend pret : http://127.0.0.1:$BACKEND_PORT/health"
fi

if [ "$FRONT_EXISTING" -eq 0 ]; then
  rm -f "$LOG_DIR/frontend.log"
  say "Demarrage du frontend (port $FRONTEND_PORT)"
  ( cd "$FRONTEND_DIR" && export PFA_API_URL="http://127.0.0.1:$BACKEND_PORT" && exec node node_modules/vite/bin/vite.js --port "$FRONTEND_PORT" --strictPort ) > "$LOG_DIR/frontend.log" 2>&1 &
  FRONTEND_PID=$!
  i=0
  while [ "$i" -lt 120 ]; do
    if ! kill -0 "$FRONTEND_PID" 2>/dev/null; then break; fi
    if frontend_casafjib "$FRONTEND_PORT"; then break; fi
    sleep 0.5
    i=$((i + 1))
  done
  if ! frontend_casafjib "$FRONTEND_PORT"; then
    show_log_tail "$LOG_DIR/frontend.log"
    fail "Le frontend n'a pas demarre sur le port $FRONTEND_PORT. Voir $LOG_DIR/frontend.log."
  fi
  ok "Frontend pret : http://localhost:$FRONTEND_PORT"
fi

PLANNER_URL="http://localhost:$FRONTEND_PORT/#planner"
printf '\n============================================================\n'
printf '  Casa Fjib est pret : %s\n' "$PLANNER_URL"
printf "  Cliquez sur 'Utiliser ma position actuelle' et autorisez\n"
printf '  le navigateur (et Windows/macOS si demande).\n'
printf '  Logs : logs/backend.log, logs/frontend.log\n'
printf '============================================================\n'
case "$(uname -s)" in
  Darwin)
    printf '  Localisation macOS : Reglages Systeme > Confidentialite et securite >\n'
    printf '  Service de localisation : activez votre navigateur, et gardez le Wi-Fi actif.\n'
    ;;
  Linux)
    printf '  Localisation Linux : activez le service de localisation (GeoClue)\n'
    printf '  et gardez le Wi-Fi actif.\n'
    ;;
esac

if [ "$NO_BROWSER" -eq 0 ]; then
  if command -v open >/dev/null 2>&1; then
    open "$PLANNER_URL" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$PLANNER_URL" >/dev/null 2>&1 || true
  fi
fi

if [ "$BACKEND_EXISTING" -eq 1 ] && [ "$FRONT_EXISTING" -eq 1 ]; then
  echo "Les deux serveurs etaient deja en cours ; cette fenetre peut etre fermee."
  exit 0
fi

echo "Appuyez sur Ctrl+C pour arreter Casa Fjib."
while true; do
  if [ -n "$BACKEND_PID" ] && ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    warn "Le backend s'est arrete (voir logs/backend.log)."
    break
  fi
  if [ -n "$FRONTEND_PID" ] && ! kill -0 "$FRONTEND_PID" 2>/dev/null; then
    warn "Le frontend s'est arrete (voir logs/frontend.log)."
    break
  fi
  sleep 1
done
