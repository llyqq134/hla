#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
first=true
for method in compute io; do
  for rate in 10 30 60; do
    if [[ $first == false ]]; then
      sleep 120
    fi
    first=false
    echo "GET /$method — $rate RPS"
    k6 run --no-connection-reuse -e METHOD="$method" -e RATE="$rate" ./test-compute.js
  done
done
