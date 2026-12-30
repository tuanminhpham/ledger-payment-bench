#!/bin/bash
# This experiment runs four paired trials, each on two concurrent, separate private networks.
set -eu
mkdir -p heavy
for k in ${*:-0 1 2 3}; do
 seed=$((1300+k))
 one=$((18000+100*k)); two=$((one+50))
 if [ $((k%2)) -eq 0 ]; then a=5000; b=4500; else a=4500; b=5000; fi
 python3 -u trial.py heavy/${seed}_${a} "$one" "$a" "$seed" 190 45 >heavy/${seed}_${a}.out 2>&1 &
 f=$!
 python3 -u trial.py heavy/${seed}_${b} "$two" "$b" "$seed" 190 45 >heavy/${seed}_${b}.out 2>&1 &
 s=$!
 wait "$f"; wait "$s"
 grep RESULT heavy/${seed}_*.out
done
