# Contributing

Issues and pull requests are welcome: a wrong issue in `results/mechanical.csv`, a reference the parser misreads, a
fix, or a question.

## Run the checks

The tools are Python 3 with the standard library only. The Lean part needs Lean 4.35 (see `lean-toolchain`).

```sh
python3 tools/check_fixtures.py         # the fixtures match SCHEMA.md
python3 tools/resolve.py --selftest     # the resolver gives the outcomes the Lean tests state
python3 tests/structure/test_fixtures.py   # the structure parser matches the fixtures
lake build                              # the Lean kernel and the generated fixture modules
python3 tests/lean/check.py             # lake build, no sorry or extra axioms, and planted errors that must fail
python3 tools/deontic.py --selftest     # Plan K: the generator's mirror of the clash checks in NoLaw/Kernel/Deontic.lean
python3 tools/read/formal.py --selftest && python3 tools/read/merge.py --selftest   # Plan K steps 3 and 4, offline
```

`tests/lean/check.py` takes about 9 minutes. One of its checks rewrites files in `NoLaw/` and then writes them back. Run
`git status` afterwards to make sure nothing is left changed.

The reference parser's check needs Lovdata's open data in `corpus/`:

```sh
tools/fetch_corpus.sh                   # download the open data into corpus/ (not committed)
python3 tests/refs/check.py             # tools/refs_no.py against the labelled rows; give a path if corpus/ is elsewhere
```

## Add labelled rows in `tests/refs/`

`tests/refs/candidates.csv` holds reference strings from the corpus, each with the reading the parser should give.
[tests/refs/README.md](tests/refs/README.md) has the label syntax and the conventions. In short:

- Fill in `expected` in the label syntax. Don't change the other columns.
- Add new rows at the end, with the next `C` id.
- Never rerun `tests/refs/make_candidates.py` over the labelled file.
- Say who checked a new label. If no person did, mark it AI-checked, as the README does.

## Licence

The code and the schema are CC0 1.0 (see `LICENSE`). By sending a change you agree to release it under CC0.

Lovdata's data in `fixtures/xml/`, `data/titles.jsonl` and the quotes in `results/` is under the
[Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/no/2.0), source: Lovdata. It is not
covered by `LICENSE`.
