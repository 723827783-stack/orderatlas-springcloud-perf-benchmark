#!/usr/bin/env bash
# Build the three Spring Boot modules (gateway, order-service, catalog-service).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=env.sh
source "$ROOT/scripts/env.sh"
cd "$ROOT"
"$MVN_BIN" -B -ntp -DskipTests package "$@"
