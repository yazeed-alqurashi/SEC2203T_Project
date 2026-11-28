#!/usr/bin/env bash
# Phase 5.3 - shortcut for macOS / Linux / Git Bash. All logic is in 04_backup_restore.py.
# Usage:  ./04_backup_restore.sh backup | restore <file.sql.gz> | demo
set -euo pipefail
PY=$(command -v python || command -v python3)
exec "$PY" "$(dirname "$0")/04_backup_restore.py" "$@"
