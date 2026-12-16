# Fixtures

There are seven Lovdata documents in `xml/`. `expected/` holds the `structure.jsonl` rows (SCHEMA.md 5) that a correct
parser emits for each document's main body. Rows inside `vedlegg` units are not included (SCHEMA.md 10).

| File | Document | What it tests |
|---|---|---|
| `nl-19500714-010` | valutalova (nynorsk) | repealed paragrafs left out entirely (only §§ 4, 7, 8, 10), roman list `I`–`IX` with nested `a`/`b`, no `dateInForce`, a reference to "forvaltningslova" (nynorsk form) |
| `nl-19880506-022` | permitteringslønnsloven | numbered ledd with headings and `avsnitt` inside, `§3a`, `§3b` repealed, an elided ledd (`– – –`) |
| `sf-20140701-1019` | forskrift om redningsredskaper på skip | `Hjemmel:` header, bokstav lists, repealed `§5a` and `§9a`, a SOLAS annex (excluded) |
| `sf-20250624-1308` | forskrift om kontroll av roro-skip | `Hjemmel:` header, links to ledd (`…/ledd/2`), annexes (excluded) |
| `nl-20101217-084` | an amending act not yet in force | `future` paragraf `§12-17` under `kapI`, roman units `kapI`/`kapII` |
| `nl-20250527-018` | DORA-loven | plain numbered ledd "(1) …", `leddfortsettelse` (`tail_prefix`), a 14-item bokstav list |
| `sf-20220922-1630` | forskrift om rekvirering av narkotika | numeric chapters `kap1`–`kap5`, in-force `§N-M` paragrafs, `nr.` lists with nested bokstav |

Not covered: a lowercase roman list (`type="i"`) in a main body. In small documents it appears only in annexes.

How `expected/` was made:
- **Drafting:** a throwaway tree-walking extractor wrote the rows.
- **Count check:** for all seven documents, independent regex counts on the raw XML (paragrafs, ledd, avsnitt, list
  items, chapters) were compared with the row counts by kind. They all match.
- **Reading:** Claude read the raw XML of parts of valutalova and permitteringslønnsloven. For the rest, only the counts
  were checked.
- **Not yet checked:** the `label`, `title` and `text_prefix` values of the other five documents have not been read
  against the source. No human has checked any of them. Before lane A treats them as ground truth, a Norwegian
  reader should spot-check about 20 rows against lovdata.no.

`python3 tools/check_fixtures.py` checks that the rows are well-formed. Add `--against out/structure.jsonl` to
compare a parser's output with them; this is lane A's done check.
