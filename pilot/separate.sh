#!/bin/bash
# This experiment runs two diagnostic pairs, each on two concurrent, separate private networks.
set -eu
mkdir -p isolated
for k in ${*:-0 1}; do
 seed=$((1300+k))
 one=$((20000+100*k)); two=$((one+50))
 if [ $((k%2)) -eq 0 ]; then a=5000; b=4500; else a=4500; b=5000; fi
 python3 -u isolate.py isolated/${seed}_${a} "$one" "$a" "$seed" 190 45 >isolated/${seed}_${a}.out 2>&1 &
 f=$!
 python3 -u isolate.py isolated/${seed}_${b} "$two" "$b" "$seed" 190 45 >isolated/${seed}_${b}.out 2>&1 &
 s=$!
 wait "$f"; wait "$s"
 grep RESULT isolated/${seed}_*.out
done
