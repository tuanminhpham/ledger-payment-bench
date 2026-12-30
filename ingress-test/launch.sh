#!/bin/bash
set -eu
export NO_PROXY=127.0.0.1,localhost OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p trials
for seed in 3500 3501 3502 3503; do
 echo "Start $seed" $(date -u +%T)
 pids=()
 for i in 0 1 2 3; do
   pos=$(((i+seed)%4))
   arm=(A C A C)
   mode=(contrast contrast identical identical)
   path=trials/${seed}_${mode[$pos]}_${arm[$pos]}
   base=$((27600+500*(seed-3500)+100*i))
   if [ -f "$path/end.json" ];then continue;fi
   if [ -d "$path" ];then echo "Inspect incomplete run $path";exit 2;fi
   python3 -u run_one.py "$path" "$base" "$seed" "${arm[$pos]}" "${mode[$pos]}" >"$path.log" 2>&1 &
   pids+=($!)
   sleep .55
 done
 failed=0; for p in "${pids[@]}";do wait "$p" || failed=1;done; if [ "$failed" != 0 ];then exit 2;fi
 echo "Complete $seed" $(date -u +%T)
done
