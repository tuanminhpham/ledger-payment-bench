#!/usr/bin/env bash
set -euo pipefail
umask 077
case "$1" in 93[0-2][0-9]|933[01]) ;; *) exit 2;; esac
mkdir trials export
sha256sum -c frozen.txt
for k in 0 1 2 3; do
  python3 -u measure.py "$1" "$k"
done
python3 ../transfer-test/verify_xdr.py trials/*_*_? > export/verified.jsonl
test "$(wc -l < export/verified.jsonl)" -eq 4
python3 records.py "$1"
sha256sum export/*
