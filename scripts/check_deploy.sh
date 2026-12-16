#!/usr/bin/env bash
# Disposable CI stack with local CA and no host port mappings.
set -euo pipefail
export FLOWPILOT_PUBLIC_HOST=work.example.test
export FLOWPILOT_PRIVATE
FLOWPILOT_PRIVATE=$(mktemp -d)
openssl rand -hex 32 > "$FLOWPILOT_PRIVATE/csrf"
sudo chown -R 10001:10001 "$FLOWPILOT_PRIVATE"
project="flowpilot-ci-${GITHUB_RUN_ID:-$$}"
compose=(docker compose -p "$project" -f deploy/compose.yaml -f deploy/ci.yaml)
trap '"${compose[@]}" down -v' EXIT
"${compose[@]}" config --quiet
"${compose[@]}" build primary
docker run --rm -e FLOWPILOT_PUBLIC_HOST -v "$PWD/deploy:/etc/caddy:ro" caddy:2-alpine caddy validate --config /etc/caddy/Caddyfile
"${compose[@]}" up -d edge
"${compose[@]}" run --rm --entrypoint promtool monitor check config /etc/prometheus/prometheus.yml
"${compose[@]}" run --rm --entrypoint python primary -c '
from pathlib import Path
from secrets import token_hex
from flowpilot.identity import Principal, provision
provision(Path("/data"), Principal("test","review","reviewer"), token_hex(24))
'
"${compose[@]}" up -d --no-build
for i in {1..40}; do
  if "${compose[@]}" exec -T primary python - <<'PY'
import httpx
with httpx.Client(trust_env=False,verify=False) as client:
    for port in (8000,8001):
        assert client.get(f"http://127.0.0.1:{port}/readyz").status_code == 200
        assert "flowpilot_queue" in client.get(f"http://127.0.0.1:{port}/metrics").text
    assert client.get("https://work.example.test/").status_code == 401
    assert client.get("https://work.example.test/metrics").status_code == 404
    assert client.get("http://127.0.0.1:9090/-/ready").status_code == 200
PY
  then exit 0; fi
  sleep 2
done
"${compose[@]}" logs --tail 30
exit 1
