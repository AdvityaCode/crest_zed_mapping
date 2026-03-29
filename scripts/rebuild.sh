#!/usr/bin/env bash
set -euo pipefail

# Clean rebuild — delegates to build.sh with --no-cache

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec "${SCRIPT_DIR}/build.sh" --no-cache "$@"
