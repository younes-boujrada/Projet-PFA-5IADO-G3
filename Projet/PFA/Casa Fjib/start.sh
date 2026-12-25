#!/usr/bin/env bash
# One-click launcher wrapper for Casa Fjib on macOS / Linux.
# Usage: ./start.sh [--no-browser] [--backend-port=8000] [--frontend-port=5173]
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/scripts/launch.sh" "$@"
