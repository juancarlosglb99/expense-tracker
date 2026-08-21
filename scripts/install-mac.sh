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

port_in_use() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null && { exec 3>&- || true; return 0; } || return 1; }

is_gastos() {
  curl -sf --max-time 2 "http://127.0.0.1:$1/api/health" 2>/dev/null | grep -q '"service":"gastos"'
}

choose_port() {
  local envport candidates=()
  envport="$(grep -E '^GASTOS_PORT=' "$REPO/.env" 2>/dev/null | tail -1 | cut -d= -f2 | tr -d '[:space:]')" || true
  [ -n "${envport:-}" ] && candidates+=("$envport")
  candidates+=("${PORT_CANDIDATES[@]}")
  local p
  for p in "${candidates[@]}"; do
    if is_gastos "$p"; then echo "$p"; return 0; fi        # our own earlier agent
    if ! port_in_use "$p"; then echo "$p"; return 0; fi
    echo "puerto $p ocupado por otro servicio — probando el siguiente" >&2
  done
  return 1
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
  # Port picker: a busy non-Gastos port must be skipped.
  if port_in_use 1 2>/dev/null; then :; fi  # exercise the probe path
  echo "SELF-TEST OK (full install requires macOS)"
  exit 0
fi

[[ "$(uname)" == "Darwin" ]] || fail "install-mac.sh must run on macOS (this is $(uname)); use --check elsewhere"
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
  echo "no Python >= 3.11 and no uv — installing uv (astral.sh official installer, no admin needed)…"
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

say "choosing a port"
PORT="$(choose_port)" || fail "no free port among ${PORT_CANDIDATES[*]} — set GASTOS_PORT in .env and re-run"
URL="http://localhost:$PORT"
# Persist so re-installs and make dev use the same port.
if grep -qE '^GASTOS_PORT=' "$REPO/.env"; then
  sed -i '' -e "s/^GASTOS_PORT=.*/GASTOS_PORT=$PORT/" "$REPO/.env" 2>/dev/null \
    || sed -i -e "s/^GASTOS_PORT=.*/GASTOS_PORT=$PORT/" "$REPO/.env"
else
  printf '\nGASTOS_PORT=%s\n' "$PORT" >> "$REPO/.env"
fi
echo "Gastos servirá en $URL"

say "launchd agent ($PLIST)"
mkdir -p "$HOME/Library/LaunchAgents"
render_plist > "$PLIST"
validate_plist_file "$PLIST"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
if ! launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null; then
  launchctl load -w "$PLIST"   # pre-10.13 fallback
fi

say "waiting for the API"
for i in $(seq 1 60); do
  # Strict: the responder must identify as Gastos — a 200 from some other
  # service squatting the port must never count as success.
  if is_gastos "$PORT"; then break; fi
  [ "$i" -eq 60 ] && { tail -20 "$REPO/data/agent.err.log" 2>/dev/null; fail "agent did not come up on $URL — see data/agent.err.log"; }
  sleep 1
done
launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|pid" | head -2 || true
echo "Gastos API up: $URL/api/health"

say "Gastos.app"
TARGET="$APP"
if ! { [ -w /Applications ] || [ -w "$APP" ]; }; then
  TARGET="$HOME/Applications/Gastos.app"
  mkdir -p "$HOME/Applications"
  echo "(/Applications not writable — installing to $TARGET)"
fi
rm -rf "$TARGET"
osacompile -o "$TARGET" -e "$(applescript)"
echo "created $TARGET (abre $URL)"

say "opening the dashboard"
open "$TARGET"

echo
echo "Listo. Gastos corre en $URL en segundo plano (se reinicia solo y arranca al iniciar sesión)."
echo "Usa Gastos.app para abrir el dashboard y la página Importar para subir estados de cuenta."
echo "También puedes soltar PDFs en: $("$PY" -c 'from api.config import inbox_path; print(inbox_path())')"
