#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_SRC="${REPO_DIR}/plugin"
PLUGIN_ID="leandro.system-health"
DEST_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/${PLUGIN_ID}"
CONFIG_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/system-health.json"
MODE="copy"

usage() {
  cat <<'EOF'
Install Omarchy System Health plugin.

Usage:
  ./install.sh          Copy plugin files into ~/.config/omarchy/plugins/leandro.system-health
  ./install.sh --link   Symlink plugin directory (recommended for development)
  ./install.sh --help   Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --link)
      MODE="link"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

mkdir -p "$(dirname "$DEST_DIR")"

if [[ -L "$DEST_DIR" || -e "$DEST_DIR" ]]; then
  rm -rf "$DEST_DIR"
fi

if [[ "$MODE" == "link" ]]; then
  ln -s "$PLUGIN_SRC" "$DEST_DIR"
  echo "Symlinked plugin -> $DEST_DIR"
else
  cp -R "$PLUGIN_SRC" "$DEST_DIR"
  rm -rf "$DEST_DIR/scripts/__pycache__" "$DEST_DIR/tests/__pycache__"
  chmod +x "$DEST_DIR"/scripts/*.py
  echo "Installed plugin -> $DEST_DIR"
fi

if [[ ! -f "$CONFIG_FILE" ]]; then
  cp "${REPO_DIR}/config.example.json" "$CONFIG_FILE"
  chmod 600 "$CONFIG_FILE"
  echo "Created default energy config -> $CONFIG_FILE"
else
  echo "Preserved existing energy config -> $CONFIG_FILE"
fi

if command -v omarchy >/dev/null 2>&1; then
  if omarchy plugin validate "$DEST_DIR"; then
    echo "Plugin manifest & QML validated successfully."
  fi
  echo ""
  echo "Next steps:"
  echo "  Add widget to your bar:  omarchy bar put ${PLUGIN_ID} --section right"
  echo "  Reload plugins (if needed): omarchy-shell shell reloadPlugins"
fi
