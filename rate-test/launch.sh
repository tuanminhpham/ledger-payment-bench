#!/bin/bash
set -eu
export NO_PROXY=127.0.0.1,localhost OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p trials
for seed in 2400 2401 2402 2403;do
 echo "Start $seed" $(date -u +%T)
 pids=()
 for i in 0 1 2; do
   pos=$(((i+seed)%3))
   arm=(A B C)
   path=trials/${seed}_${arm[$pos]}
   base=$((25400+400*(seed-2400)+100*i))
   if [ -f "$path/end.json" ];then continue;fi
   if [ -d "$path" ];then echo "Inspect incomplete run $path";exit 2;fi
   python3 -u run_one.py "$path" "$base" "$seed" "${arm[$pos]}" >"$path.log" 2>&1 &
   pids+=($!)
   sleep .55
 done
 for p in "${pids[@]}";do wait "$p";done
 echo "Complete $seed" $(date -u +%T)
done
