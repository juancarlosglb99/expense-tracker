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
URL="http://localhost:8000"
PY="$REPO/.venv/bin/python"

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
    <string>8000</string>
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

APPLESCRIPT='open location "http://localhost:8000"'

validate_plist_file() { # <path> — parse with plistlib; asserts key contents
  "$PY" - "$1" <<'EOF'
import plistlib, sys
with open(sys.argv[1], "rb") as f:
    data = plistlib.load(f)
assert data["Label"] == "lat.gastos"
assert data["KeepAlive"] is True and data["RunAtLoad"] is True
assert data["ProgramArguments"][0].endswith("/.venv/bin/python")
assert "uvicorn" in data["ProgramArguments"]
assert "PATH" in data["EnvironmentVariables"] and data["EnvironmentVariables"]["PATH"]
print("plist OK:", sys.argv[1])
EOF
}

build_all() {
  say "python env"
  bash "$REPO/scripts/setup_py.sh"
  say "web bundle (make build)"
  (cd "$REPO/web" && npm install --no-fund --no-audit && npm run build)
  [ -f "$REPO/web/dist/index.html" ] || fail "web/dist/index.html missing after build"
}

if [[ "${1:-}" == "--check" ]]; then
  say "self-test (portable): render + validate agent plist and app script"
  [ -x "$PY" ] || bash "$REPO/scripts/setup_py.sh"
  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP"' EXIT
  render_plist > "$TMP/$LABEL.plist"
  validate_plist_file "$TMP/$LABEL.plist"
  printf '%s\n' "$APPLESCRIPT" > "$TMP/gastos.applescript"
  grep -q "localhost:8000" "$TMP/gastos.applescript"
  echo "app script OK: $APPLESCRIPT"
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
  if curl -sf "$URL/api/health" >/dev/null 2>&1; then break; fi
  [ "$i" -eq 60 ] && { tail -20 "$REPO/data/agent.err.log" 2>/dev/null; fail "agent did not come up — see data/agent.err.log"; }
  sleep 1
done
launchctl print "gui/$(id -u)/$LABEL" 2>/dev/null | grep -E "state|pid" | head -2 || true
echo "API up: $URL/api/health"

say "Gastos.app"
TARGET="$APP"
if ! { [ -w /Applications ] || [ -w "$APP" ]; }; then
  TARGET="$HOME/Applications/Gastos.app"
  mkdir -p "$HOME/Applications"
  echo "(/Applications not writable — installing to $TARGET)"
fi
rm -rf "$TARGET"
osacompile -o "$TARGET" -e "$APPLESCRIPT"
echo "created $TARGET"

say "opening the dashboard"
open "$TARGET"

echo
echo "Listo. Gastos corre en segundo plano (se reinicia solo y arranca al iniciar sesión)."
echo "Usa Gastos.app para abrir el dashboard y la página Importar para subir estados de cuenta."
echo "También puedes soltar PDFs en: $("$PY" -c 'from api.config import inbox_path; print(inbox_path())')"
