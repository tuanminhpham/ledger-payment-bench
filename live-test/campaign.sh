#!/usr/bin/env bash
set -euo pipefail
umask 077
case "$1" in 610[0-9]|611[01]) ;; *) exit 2;; esac
mkdir trials export
sha256sum -c frozen.txt
for k in 0 1 2 3; do
  python3 -u measure.py "$1" "$k"
done
python3 export.py "$1"
python3 ../transfer-test/verify_xdr.py trials/*_*_? > export/verified.jsonl
test "$(wc -l < export/verified.jsonl)" -eq 4
python3 replay.py --smoke export
python3 analyze.py --smoke export
sha256sum export/*
