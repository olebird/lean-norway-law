# lean-norway-law

Norwegian law in force (lover and sentrale forskrifter), written in Lean 4, so that a proof checker can show where the
text fails: broken references, invalid hjemmel, numbering faults, outdated bodies, and logic faults.

**Status:** Phase 0 is done (contract, corpus measurement, fixtures). The work is split into parallel lanes in [PLAN.md](PLAN.md).

| File | What |
|---|---|
| [PLAN.md](PLAN.md) | phases, parallel lanes, done checks |
| [SCHEMA.md](SCHEMA.md) | the data contract every lane writes to |
| [REPORT.md](REPORT.md) | corpus numbers and what Lovdata's markup gives |
| [fixtures/](fixtures/) | seven documents with their expected structure |
| `data/titles.jsonl` | short titles and abbreviations mapped to Lovdata IDs |
| `NoLaw/Kernel/` | the Lean kernel, forked from [lexifina/lean-romania-law](https://github.com/lexifina/lean-romania-law) (CC0) |

## Run

```sh
tools/fetch_corpus.sh                       # Lovdata open data into corpus/ (not committed)
python3 tools/measure_corpus.py             # corpus counts
python3 tools/build_titles.py > data/titles.jsonl
python3 tools/check_fixtures.py             # fixtures match SCHEMA.md
lake build                                  # Lean 4.35, core only
```

## Licence and sources

The code and the schema are CC0 1.0 (see `LICENSE`). Lovdata's data in `fixtures/xml/` and `data/titles.jsonl` is
not covered by `LICENSE`. The legal texts come from Lovdata's open data under the
[Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/no/2.0), source: Lovdata. Laws and
regulations themselves are not protected by copyright (åndsverkloven § 14).
