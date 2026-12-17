#!/usr/bin/env bash
set -euo pipefail

PLUGIN_ID="leandro.system-health"
DEST_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/${PLUGIN_ID}"
CONFIG_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/system-health.json"
PURGE_CONFIG=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --purge-config)
      PURGE_CONFIG=true
      shift
      ;;
    -h|--help)
      echo "Usage: ./uninstall.sh [--purge-config]"
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

if [[ -L "$DEST_DIR" || -e "$DEST_DIR" ]]; then
  rm -rf "$DEST_DIR"
  echo "Removed plugin -> $DEST_DIR"
else
  echo "Plugin not installed at $DEST_DIR"
fi

if [[ "$PURGE_CONFIG" == true && -f "$CONFIG_FILE" ]]; then
  rm -f "$CONFIG_FILE"
  echo "Removed energy config -> $CONFIG_FILE"
fi
