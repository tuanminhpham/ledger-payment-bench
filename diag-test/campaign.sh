#!/usr/bin/env bash
set -euo pipefail
umask 077
case "$1" in 950[0-9]|951[01]|96[0-2][0-9]|963[01]) ;; *) exit 2;; esac
mkdir trials export
sha256sum -c acquisition.txt
for k in 0 1; do
  python3 -u measure.py "$1" "$k"
done
python3 ../transfer-test/verify_xdr.py trials/*_*_? > export/verified.jsonl
test "$(wc -l < export/verified.jsonl)" -eq 2
python3 export.py "$1"
sha256sum export/*
