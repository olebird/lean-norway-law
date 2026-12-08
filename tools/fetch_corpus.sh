#!/bin/sh
# Download Lovdata's open data (NLOD 2.0) into corpus/ and record when it was fetched.
set -eu
cd "$(dirname "$0")/.."
mkdir -p corpus
for f in gjeldende-lover gjeldende-sentrale-forskrifter; do
  curl -sfSL -o "corpus/$f.tar.bz2" "https://api.lovdata.no/v1/publicData/get/$f.tar.bz2"
  rm -rf "corpus/$f" && mkdir -p "corpus/$f" && tar -xjf "corpus/$f.tar.bz2" -C "corpus/$f"
done
date -u +%Y-%m-%dT%H:%MZ > corpus/FETCHED
echo "corpus fetched $(cat corpus/FETCHED)"
