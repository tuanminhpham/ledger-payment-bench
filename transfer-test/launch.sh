#!/bin/bash
set -eu
umask 077
export NO_PROXY=127.0.0.1,localhost OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p trials
seed=$1
which_mode=$2
case "$seed" in 460[0-7]|510[0-3]) ;; *) exit 2 ;; esac
case "$which_mode" in steady|surge|both) ;; *) exit 2 ;; esac
pids=()
for i in 0 1 2 3; do
  pos=$(((i+seed)%4))
  arm=(A C A C)
  mode=(steady steady surge surge)
  if [ "$which_mode" != both ] && [ "$which_mode" != "${mode[$pos]}" ]; then continue; fi
  path=trials/${seed}_${mode[$pos]}_${arm[$pos]}
  base=$((18000+500*(seed%100)+100*i))
  if [ -f "$path/end.json" ]; then continue; fi
  if [ -d "$path" ]; then echo "Inspect incomplete run $path"; exit 2; fi
  echo "Starting $path"
  python3 -u run_one.py "$path" "$base" "$seed" "${arm[$pos]}" "${mode[$pos]}" >"$path.log" 2>&1 &
  pids+=($!)
  sleep .55
done
failed=0
for p in "${pids[@]}"; do wait "$p" || failed=1; done
if [ "$failed" != 0 ]; then echo "Inspect incomplete trial locally"; exit 2; fi
echo "Complete $seed $which_mode"
