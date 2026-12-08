# Fixtures

There are six Lovdata documents in `xml/`. `expected/` holds the `structure.jsonl` rows (SCHEMA.md 5) that a correct
parser emits for each document's main body. Rows inside `vedlegg` units are not included (SCHEMA.md 9).

| File | Document | What it tests |
|---|---|---|
| `nl-19500714-010` | valutalova (nynorsk) | repealed paragrafs left out entirely (only §§ 4, 7, 8, 10), roman list `I`–`IX` with nested `a`/`b`, no `dateInForce`, a reference to "forvaltningslova" (nynorsk form) |
| `nl-19880506-022` | permitteringslønnsloven | numbered ledd with headings and `avsnitt` inside, `§3a`, `§3b` repealed, an elided ledd (`– – –`) |
| `sf-20140701-1019` | forskrift om redningsredskaper på skip | `Hjemmel:` header, bokstav lists, repealed `§5a` and `§9a`, a SOLAS annex (excluded) |
| `sf-20250624-1308` | forskrift om kontroll av roro-skip | `Hjemmel:` header, links to ledd (`…/ledd/2`), annexes (excluded) |
| `nl-20101217-084` | an amending act not yet in force | `future` paragraf `§12-17` under `kapI`, roman units `kapI`/`kapII` |
| `nl-20250527-018` | DORA-loven | plain numbered ledd "(1) …", `leddfortsettelse` (`tail_prefix`), a 14-item bokstav list |

How `expected/` was made: a throwaway extractor drafted the rows. Claude then checked them against the XML and the
rendered text, document by document. They have not had a human check yet: before lane A treats them as ground truth,
a Norwegian reader should spot-check about 20 rows against lovdata.no.

`python3 tools/check_fixtures.py` checks that the rows are well-formed. Add `--against out/structure.jsonl` to
compare a parser's output with them; this is lane A's done check.
