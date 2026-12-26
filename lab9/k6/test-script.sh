#!/usr/bin/env bash 

for RATE in 20 50 100 150; do 
  k6 run --no-connection-reuse -e RATE=$RATE ./test-overload.js
  if (( $RATE!=150 ))
  then
    sleep 120
  fi
done
