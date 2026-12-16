#!/bin/sh
# Build the corpus Lean (out/lean, from tools/gen_lean.py --root Corpus) a few modules at a time.
# One fault module peaks near 3 GB, and Lake alone would run one per core, so J (default 4) caps them.
#     sh tools/build_corpus.sh            J=2 sh tools/build_corpus.sh
set -e
cd "$(dirname "$0")/.."
J=${J:-4}
mods() { ls out/lean/Corpus/$1/*.lean | sed 's|^out/lean/||; s|\.lean$||; s|/|.|g; s|^|+|'; }
mods S | xargs -n "$J" lake build -q
mods F | xargs -n "$J" lake build -q
mods R | xargs -n "$J" lake build -q
[ -d out/lean/Corpus/N ] && mods N | xargs -n "$J" lake build -q   # rules, from gen_lean.py --rules
[ -d out/lean/Corpus/D ] && mods D | xargs -n "$J" lake build -q   # Plan K, from gen_lean.py --formal
lake build Corpus
