#!/usr/bin/env bash
# One-shot macOS installer: build → launchd agent (login + KeepAlive) →
# /Applications/Gastos.app → open the dashboard. Idempotent; re-run anytime
# (e.g. after `git pull`) to rebuild and restart the agent.
#
#   ./scripts/install-mac.sh           full install (macOS only)
#   ./scripts/install-mac.sh --check   portable self-test: render + validate the
#                                      launchd plist and app script, no changes
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="lat.gastos"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
APP="/Applications/Gastos.app"
PY="$REPO/.venv/bin/python"

# Port: prefer GASTOS_PORT from .env, else 8000, else the first free fallback.
# A port already serving Gastos itself (an earlier install) is reused; a port
# held by anything else is skipped — dev machines often have 8000 taken.
PORT_CANDIDATES=(8000 8642 8643 8644 8645)

# curl-based probe (no bash /dev/tcp — macOS ships bash 3.2 and net
# redirections there are not reliable): exit 7 = connection refused = free;
# any other outcome means something is listening.
port_in_use() {
  local rc=0
  curl -s --max-time 2 -o /dev/null "http://127.0.0.1:$1/" 2>/dev/null || rc=$?
  [ "$rc" -ne 7 ]
}

is_gastos() {
  curl -sf --max-time 2 "http://127.0.0.1:$1/api/health" 2>/dev/null | grep -q '"service":"gastos"'
}

# Candidate order: the .env pin first, then the defaults (deduped).
candidate_ports() {
  local envport p
  envport="$(grep -E '^GASTOS_PORT=' "$REPO/.env" 2>/dev/null | tail -1 | cut -d= -f2 | tr -d '[:space:]')" || true
  [ -n "${envport:-}" ] && echo "$envport"
  for p in "${PORT_CANDIDATES[@]}"; do
    [ "$p" != "${envport:-}" ] && echo "$p"
  done
}

PORT=8000  # resolved for real during install; --check renders with the default
URL="http://localhost:$PORT"

say()  { printf '\033[1;36m==> %s\033[0m\n' "$*"; }
fail() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

xml_escape() {
  local s=$1
  s=${s//&/&amp;}; s=${s//</&lt;}; s=${s//>/&gt;}
  printf '%s' "$s"
}

# The agent must find the `claude` CLI: capture the INSTALLING user's PATH
# (launchd agents otherwise run with a minimal system PATH).
render_plist() {
  local escaped_path escaped_repo
  escaped_path="$(xml_escape "$PATH")"
  escaped_repo="$(xml_escape "$REPO")"
  cat <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$escaped_repo/.venv/bin/python</string>
    <string>-m</string>
    <string>uvicorn</string>
    <string>api.main:app</string>
    <string>--host</string>
    <string>127.0.0.1</string>
    <string>--port</string>
    <string>$PORT</string>
  </array>
  <key>WorkingDirectory</key><string>$escaped_repo</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$escaped_path</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$escaped_repo/data/agent.out.log</string>
  <key>StandardErrorPath</key><string>$escaped_repo/data/agent.err.log</string>
</dict>
</plist>
PLIST
}

applescript() { printf 'open location "%s"' "$URL"; }

validate_plist_file() { # <path> — parse with plistlib; asserts key contents
  "$PY" - "$1" <<'EOF'
import plistlib, sys
with open(sys.argv[1], "rb") as f:
    data = plistlib.load(f)
assert data["Label"] == "lat.gastos"
assert data["KeepAlive"] is True and data["RunAtLoad"] is True
assert data["ProgramArguments"][0].endswith("/.venv/bin/python")
assert "uvicorn" in data["ProgramArguments"]
args = data["ProgramArguments"]
port = args[args.index("--port") + 1]
assert port.isdigit() and 1024 <= int(port) <= 65535, port
assert "PATH" in data["EnvironmentVariables"] and data["EnvironmentVariables"]["PATH"]
print("plist OK:", sys.argv[1], "(port", port + ")")
EOF
}

build_all() {
  say "python env"
  bash "$REPO/scripts/setup_py.sh"
  say "web bundle (make build)"
  (cd "$REPO/web" && npm install --no-fund --no-audit && npm run build)
  [ -f "$REPO/web/dist/index.html" ] || fail "web/dist/index.html missing after build"
}

# Test hook: `GASTOS_INSTALL_LIB=1 source install-mac.sh` defines the functions
# above and stops here — lets tests exercise the real port/health logic.
if [[ "${GASTOS_INSTALL_LIB:-}" == "1" ]]; then
  return 0 2>/dev/null || exit 0
fi

if [[ "${1:-}" == "--status" ]]; then
  say "estado de Gastos"
  ENVPORT="$(grep -E '^GASTOS_PORT=' "$REPO/.env" 2>/dev/null | tail -1 | cut -d= -f2 | tr -d '[:space:]')" || true
  P="${ENVPORT:-8000}"
  echo "repo: $REPO @ $(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo '?')"
  echo "puerto configurado: ${ENVPORT:-'(ninguno; default 8000)'}"
  if [[ "$(uname)" == "Darwin" ]]; then
    launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|pid|last exit" | head -3 \
      || echo "agente $LABEL: NO cargado"
  fi
  echo "salud en :$P -> $(curl -sf --max-time 2 "http://127.0.0.1:$P/api/health" 2>/dev/null || echo 'sin respuesta')"
  if is_gastos "$P"; then echo "-> Gastos responde en http://localhost:$P"; else echo "-> lo que responde en :$P NO es Gastos"; fi
  echo "--- data/agent.err.log (últimas 10):"
  tail -10 "$REPO/data/agent.err.log" 2>/dev/null || echo "(sin log)"
  exit 0
fi

if [[ "${1:-}" == "--check" ]]; then
  say "self-test (portable): render + validate agent plist and app script"
  [ -x "$PY" ] || bash "$REPO/scripts/setup_py.sh"
  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP"' EXIT
  render_plist > "$TMP/$LABEL.plist"
  validate_plist_file "$TMP/$LABEL.plist"
  applescript > "$TMP/gastos.applescript"
  grep -q "localhost:$PORT" "$TMP/gastos.applescript"
  echo "app script OK: $(applescript)"
  # macOS ships bash 3.2, which mis-parses $var immediately followed by a
  # multibyte character (variable name absorbs it; set -u then aborts).
  # Refuse to ship any such adjacency in this script.
  if LC_ALL=C grep -n '\$[A-Za-z_][A-Za-z0-9_]*[^ -~]' "$0"; then
    fail "bash-3.2 hazard: \$var directly followed by a non-ASCII character (lines above)"
  fi
  echo "bash-3.2 adjacency lint OK"
  echo "SELF-TEST OK (full install requires macOS)"
  exit 0
fi

[[ "$(uname)" == "Darwin" ]] || fail "install-mac.sh must run on macOS (this is $(uname)); use --check elsewhere"

# Everything below is logged to data/install.log (kept across runs) so a failed
# install can be diagnosed by pasting that file.
mkdir -p "$REPO/data"
exec > >(tee -a "$REPO/data/install.log") 2>&1
echo "=== install $(date) · installer @ $(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo '?')"

command -v npm >/dev/null || fail "node/npm not found — install Node 20+ (e.g. brew install node, or nodejs.org)"
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
[ "$NODE_MAJOR" -ge 20 ] || fail "Node $(node -v 2>/dev/null) is too old — need 20+ (brew upgrade node, or nodejs.org)"

# Python toolchain: self-bootstrapping. Accept uv or any Python >= 3.11 (the
# suite is certified on 3.11/3.12; macOS CLT's 3.9 is too old). With neither,
# install uv via its official standalone installer (lands in ~/.local/bin, no
# admin needed) — uv then downloads a managed Python 3.12 on its own.
have_toolchain() {
  command -v uv >/dev/null 2>&1 && return 0
  for candidate in python3.13 python3.12 python3.11; do
    command -v "$candidate" >/dev/null 2>&1 && return 0
  done
  command -v python3 >/dev/null 2>&1 \
    && python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null
}

say "python toolchain"
export PATH="$HOME/.local/bin:$PATH"
if ! have_toolchain; then
  echo "no Python >= 3.11 and no uv — installing uv (astral.sh official installer, no admin needed)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  hash -r
fi
have_toolchain \
  || fail "could not obtain a Python toolchain automatically — install one manually (brew install uv  # or: brew install python@3.12) and re-run"
if command -v uv >/dev/null 2>&1; then echo "using $(uv --version)"; else echo "using $(python3 --version 2>&1)"; fi

command -v claude >/dev/null \
  || echo "WARNING: 'claude' CLI not found — install Claude Code and log in, or PDF extraction will refuse to run"

build_all

say "config + inbox"
[ -f "$REPO/.env" ] || cp "$REPO/.env.example" "$REPO/.env"
"$PY" -c "from api.config import inbox_path; print('inbox:', inbox_path())"
mkdir -p "$REPO/data"

say "launchd agent ($PLIST)"
mkdir -p "$HOME/Library/LaunchAgents"

# Fully unload any previous agent and WAIT until launchd forgets it — a
# bootstrap issued while the old service is still draining fails, and the dying
# server can still answer health checks for a moment (observed: the install
# declared success against a SIGTERMed process, then nothing was left running).
drain_agent() {
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  local i
  for i in $(seq 1 30); do
    launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || return 0
    sleep 0.5
  done
  return 0  # proceed; the bootstrap retry below copes with stragglers
}

# Load the agent on one port. Success requires BOTH: launchd reports the new
# service as running, and the responder identifies as service=gastos.
try_agent() {
  PORT="$1"
  URL="http://localhost:$PORT"
  render_plist > "$PLIST"
  validate_plist_file "$PLIST" >/dev/null
  drain_agent

  local loaded="" i
  for i in 1 2 3 4 5; do
    if launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>"$REPO/data/bootstrap.err.log"; then
      loaded=1
      break
    fi
    sleep 1
    launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  done
  if [ -z "$loaded" ]; then
    echo "launchctl bootstrap falló: $(cat "$REPO/data/bootstrap.err.log" 2>/dev/null | head -1)"
    if ! launchctl load -w "$PLIST" 2>&1; then   # pre-10.13 fallback
      echo "no se pudo cargar el agente en el puerto $PORT"
      return 1
    fi
  fi

  for i in $(seq 1 25); do
    if launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -q "state = running" \
      && is_gastos "$PORT"; then
      return 0
    fi
    sleep 1
  done
  return 1
}

# Self-healing: walk the candidates; skip ports visibly held by another app,
# and even if a probe misjudges, a failed bind just advances to the next port.
INSTALLED=""
for p in $(candidate_ports); do
  if ! is_gastos "$p" && port_in_use "$p"; then
    echo "puerto $p ocupado por otro servicio — probando el siguiente"
    continue
  fi
  echo "intentando puerto $p ..."
  if try_agent "$p"; then
    INSTALLED="$p"
    break
  fi
  echo "el agente no respondió en el puerto $p — probando el siguiente"
done
if [ -z "$INSTALLED" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  echo "--- data/agent.err.log (últimas líneas):"
  tail -20 "$REPO/data/agent.err.log" 2>/dev/null || true
  fail "el agente no levantó en ningún puerto (${PORT_CANDIDATES[*]}) — manda data/install.log"
fi
PORT="$INSTALLED"
URL="http://localhost:$PORT"

# Persist so re-installs and make dev use the same port.
if grep -qE '^GASTOS_PORT=' "$REPO/.env"; then
  sed -i '' -e "s/^GASTOS_PORT=.*/GASTOS_PORT=$PORT/" "$REPO/.env" 2>/dev/null \
    || sed -i -e "s/^GASTOS_PORT=.*/GASTOS_PORT=$PORT/" "$REPO/.env"
else
  printf '\nGASTOS_PORT=%s\n' "$PORT" >> "$REPO/.env"
fi
launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|pid" | head -2 || true
echo "Gastos API up: $URL/api/health"

say "Gastos.app"
TARGET="$APP"
if ! { [ -w /Applications ] || [ -w "$APP" ]; }; then
  TARGET="$HOME/Applications/Gastos.app"
  mkdir -p "$HOME/Applications"
  echo "(/Applications not writable — installing to $TARGET)"
fi
# Remove stale copies in BOTH locations so no old app keeps pointing at an
# old port.
rm -rf "$HOME/Applications/Gastos.app" 2>/dev/null || true
[ -w /Applications ] && rm -rf "/Applications/Gastos.app" 2>/dev/null || true
osacompile -o "$TARGET" -e "$(applescript)"
echo "created $TARGET (abre $URL)"

say "opening the dashboard"
open "$TARGET"

echo
echo "Listo. Gastos corre en $URL en segundo plano (se reinicia solo y arranca al iniciar sesión)."
echo "Usa Gastos.app para abrir el dashboard y la página Importar para subir estados de cuenta."
echo "También puedes soltar PDFs en: $("$PY" -c 'from api.config import inbox_path; print(inbox_path())')"
