#!/bin/sh
# Rerun the pipeline on fresh Lovdata data: fetch, parse, find references, resolve, write results/mechanical.csv.
# Prints how many issues there were before and after, and how many are new and gone, matched on
# (act, where, quote, points_to) rather than id, so a change in how ids are made does not count as a change.
set -eu
cd "$(dirname "$0")/.."
before=$(mktemp)
trap 'rm -f "$before"' EXIT
cp results/mechanical.csv "$before" 2>/dev/null || :
tools/fetch_corpus.sh || { sleep 60; tools/fetch_corpus.sh; }   # Lovdata sometimes resets the connection
python3 tools/parse_lovdata.py corpus --out out
python3 tools/refs_no.py corpus -o out/refs.jsonl
python3 tools/resolve.py out
python3 tools/ages.py --out out
python3 - "$before" results/mechanical.csv <<'EOF'
import collections, csv, sys
def issues(path):
    return collections.Counter((r["act"], r["where"], r["quote"], r["points_to"])
                               for r in csv.DictReader(open(path, encoding="utf-8")))
a, b = issues(sys.argv[1]), issues(sys.argv[2])
print(f"issues before {sum(a.values()):,}, after {sum(b.values()):,}: "
      f"{sum((b - a).values()):,} new, {sum((a - b).values()):,} gone")
EOF
