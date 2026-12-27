#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
for RATE in 20 50; do
  echo "GET /recommendations — $RATE RPS"
  k6 run --no-connection-reuse -e RATE="$RATE" ./test-recommendations.js
  if (( RATE == 20 )); then
    sleep 120
  fi
done
