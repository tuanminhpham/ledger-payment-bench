#!/bin/bash
set -eu
. ./env.sh
mkdir -p trials
for seed in 1300 1301 1302 1303; do
  echo "start $seed" $(date -u +%T)
  pids=()
  for i in 0 1 2 3; do
    cell=$(( (i + seed) % 4 )); rev=$((cell/2)); ms=$((5000 - 500*(cell%2)))
    base=$((22700+500*(seed-1300)+100*i))
    dir=trials/${seed}_${ms}_${rev}
    if test -f "$dir/end.json"; then continue; fi
    if test -d "$dir"; then echo "Check interrupted $dir";exit 33;fi
    python3 -u trial.py "$dir" "$base" "$ms" "$seed" 190 45 "$rev" >"$dir.log" 2>&1 &
    pids+=($!)
    sleep 0.7
  done
  for pid in "${pids[@]}"; do if ! wait "$pid"; then echo "Error seed $seed pid $pid" ;fi ; done
  echo "finish $seed" $(date -u +%T)
  grep -h 'RESULT\|Error' trials/${seed}*.log || true
done
