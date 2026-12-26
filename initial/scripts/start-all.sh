#!/usr/bin/env bash
# Build artifacts must exist (./scripts/build.sh).  Starts catalog-service :8082,
# order-service :8081 and the gateway :8080, then waits until all report UP.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=env.sh
source "$ROOT/scripts/env.sh"
RUN="$ROOT/run"
LOGS="$RUN/logs"
mkdir -p "$LOGS"

check_port_free() {
  local port="$1"
  if curl -fsS -m 1 "http://127.0.0.1:$port/actuator/health" >/dev/null 2>&1; then
    echo "ERROR: something is already healthy on :$port; run ./scripts/stop-all.sh first" >&2
    exit 1
  fi
}

start_one() {
  local name="$1" jar="$2" port="$3" heap="$4"
  if [ -f "$RUN/$name.pid" ] && kill -0 "$(cat "$RUN/$name.pid")" 2>/dev/null; then
    echo "$name already running (pid $(cat "$RUN/$name.pid"))"
    return 0
  fi
  check_port_free "$port"
  if [ ! -f "$jar" ]; then
    echo "ERROR: $jar missing — run ./scripts/build.sh first" >&2
    exit 1
  fi
  nohup "$JAVA_BIN" -Xms64m -Xmx"$heap" -jar "$jar" > "$LOGS/$name.log" 2>&1 &
  echo $! > "$RUN/$name.pid"
  echo "starting $name on :$port (pid $(cat "$RUN/$name.pid"), -Xmx$heap)"
}

wait_health() {
  local name="$1" port="$2" pidfile="$RUN/$1.pid"
  local i
  for i in $(seq 1 240); do
    if curl -fsS -m 1 "http://127.0.0.1:$port/actuator/health" 2>/dev/null | grep -q '"status":"UP"'; then
      echo "$name is UP on :$port"
      return 0
    fi
    if ! kill -0 "$(cat "$pidfile")" 2>/dev/null; then
      echo "ERROR: $name exited during startup. Last log lines:" >&2
      tail -40 "$LOGS/$name.log" >&2
      exit 1
    fi
    sleep 0.5
  done
  echo "ERROR: $name did not become healthy within 120s. Last log lines:" >&2
  tail -40 "$LOGS/$name.log" >&2
  exit 1
}

start_one catalog-service "$ROOT/catalog-service/target/catalog-service-1.0.0.jar" 8082 512m
wait_health catalog-service 8082
start_one order-service "$ROOT/order-service/target/order-service-1.0.0.jar" 8081 1024m
wait_health order-service 8081
start_one gateway "$ROOT/gateway/target/gateway-1.0.0.jar" 8080 384m
wait_health gateway 8080

echo
echo "OrderAtlas is up:  http://127.0.0.1:8080/api/orders  |  http://127.0.0.1:8080/api/catalog/products"
