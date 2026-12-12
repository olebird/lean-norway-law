# lean-norway-law

Norwegian law in force (lover and sentrale forskrifter), written in Lean 4, so that a proof checker can show where the
text fails: broken references, invalid hjemmel, numbering faults, outdated bodies, and logic faults.

| File | What |
|---|---|
| [PLAN.md](PLAN.md) | how the work is organised |
| [SCHEMA.md](SCHEMA.md) | the data formats the tools share |
| [REPORT.md](REPORT.md) | corpus numbers, what Lovdata's markup gives, and the whole corpus in Lean |
| [results/](results/) | the issues found (`mechanical.csv`), the free model's reading of the medium ones (`medium-checked.csv`) and how many are real ([precision.md](results/precision.md)) |
| [fixtures/](fixtures/) | seven documents with their expected structure |
| `data/titles.jsonl` | short titles and abbreviations mapped to Lovdata IDs |
| `NoLaw/Kernel/` | the Lean kernel, forked from [lexifina/lean-romania-law](https://github.com/lexifina/lean-romania-law) (CC0) |

## Run

```sh
tools/fetch_corpus.sh                       # Lovdata open data into corpus/ (not committed)
python3 tools/measure_corpus.py             # corpus counts
python3 tools/build_titles.py > data/titles.jsonl
python3 tools/check_fixtures.py             # fixtures match SCHEMA.md
python3 tools/parse_lovdata.py corpus --out out     # structure of every act
python3 tools/refs_no.py corpus -o out/refs.jsonl   # references found in the text
python3 tools/resolve.py out                # resolve them and write results/mechanical.csv
python3 tools/read/ui.py                    # page for the OpenRouter key and the AI reading's progress
lake build                                  # Lean 4.35, core only: the kernel and the fixtures
python3 tools/gen_lean.py --structure out/structure.jsonl --catalogue out/catalogue.jsonl \
    --refs out/refs.resolved.jsonl --faults out/faults.jsonl --out out/lean --root Corpus   # (not committed)
sh tools/build_corpus.sh                    # the kernel checks every reference that resolves and every proved fault
```

## Licence and sources

The code and the schema are CC0 1.0 (see `LICENSE`). Lovdata's data in `fixtures/xml/`, `data/titles.jsonl` and the
quotes in `results/` is not covered by `LICENSE`. The legal texts come from Lovdata's open data under the
[Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/no/2.0), source: Lovdata. Laws and
regulations themselves are not protected by copyright (åndsverkloven § 14).
