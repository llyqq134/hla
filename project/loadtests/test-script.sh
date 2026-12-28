#!/usr/bin/env bash

for rate in 10 20 30 50; do
    ./reset.sh || exit 1

    echo "Testing $rate RPS"
    k6 run -e RATE="$rate" final.js

    if [[ $rate -ne 50 ]]; then
        sleep 120
    fi
done
