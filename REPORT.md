# Report

## Corpus (Phase 0 measurement, 2026-12-08)

Source: Lovdata's open data (NLOD 2.0), `gjeldende-lover` and `gjeldende-sentrale-forskrifter`, fetched 2026-12-08.
Reproduce with `tools/fetch_corpus.sh && python3 tools/measure_corpus.py`.

| What | Count |
|---|---:|
| Documents | 5,933 |
| Laws (lover) | 753 |
| Central regulations (forskrifter) | 3,477 |
| Delegations (delegeringer) | 1,434 |
| Instructions (instrukser) | 186 |
| Decisions of the Storting (stortingsvedtak) | 83 |
| Paragrafs (`legalArticle`) | 95,788 |
| Paragrafs repealed but still present | 2,483 |
| Paragrafs not yet in force (`futureLegalArticle`) | 404 |
| Ledd (approximate, regex count) | 183,307 |
| List items (nr., bokstav) | 186,018 |
| Links to laws in the text | 116,511 |
| Links to regulations in the text | 127,059 |
| Links to EU acts in the text | 42,942 |
| Documents with a `Hjemmel:` header | 5,112 |
| Hjemmel targets | 22,066 |
| Characters of text (excluding amendment notes) | 97.4 million |
| Tokens, rough (characters / 4) | about 24 million |
| Language | 1,586 `nb`, 133 `nn`, 4,213 `no` (unspecified) |

## What the markup already gives us

- **Hjemmel is structured.** Each regulation lists its legal basis as links (`lov/2007-02-16-9/§11`). The invalid-hjemmel
  check is a join against the structure; no text parsing is needed.
- **Lovdata has linked 243k references.** How many are left unlinked is not yet known. For a reference that is linked, the act and paragraf are given. Some links
  go down to ledd (`…/ledd/2`, at least 5,800 of them) or sentence (`…/setning/1`).
- **Repealed paragrafs** usually stay as a heading, "(Opphevet)". Some acts drop them entirely (valutalova). See
  SCHEMA.md 3.
- **Not-yet-in-force text** is marked (`futureLegalArticle`, `dateInForce` = "Kongen bestemmer").
- **Old and new acts share short titles.** `forvaltningsloven` names both the 1967 act and the 2025 act, and
  `barnelova` names both the 1981 and the 2025 act. 20 names are shared by two laws, 188 by any two documents.

## How old the text around each issue is (2026-12-12)

Reproduce with `python3 tools/ages.py --out out`. For every issue, [results/ages.csv](results/ages.csv) gives a date
since which the § holding it has not changed: the latest date in the § change notes ("Endret ved lov 24 juni 1994
nr. 39 (ikr. 1 jan 1995)"), else the act's date in force; for an issue in an act's hjemmel header, the act's last
change in force. So the words of the reference have been in the law at least that long. It is not how long the
reference has been broken: the open data has only today's text, and only 278 of 5,826 repeal marks say when or by
which act. That history builds up from the weekly runs from now on. Lean adds nothing here: these are dates read
from notes, with nothing to prove.

| Text unchanged since | All 13,066 issues | The 520 medium issues |
|---|---:|---:|
| before 2000 | 3,154 (24 %) | 32 (6 %) |
| 2000–2009 | 2,693 (21 %) | 51 (10 %) |
| 2010–2019 | 3,319 (25 %) | 162 (31 %) |
| 2020 on | 3,900 (30 %) | 275 (53 %) |
| median | 11 January 2013 | 1 July 2020 |

The date comes from a change note for 2,540 issues (339 medium), the act's date in force for 6,964, the act's last
change for 2,729 in hjemmel headers, and the date in the act's id for 833. Most medium issues sit in text changed since
2020. That fits a reference being left behind when an amendment renumbers or removes its target, but the data does
not show it. A note without a commencement
date gives the amending act's own date, which may be a little before it came into force.

## The whole corpus in Lean (2026-12-08; references added 2026-12-09; rebuilt and rules added 2026-12-12)

Reproduce with `python3 tools/gen_lean.py --structure out/structure.jsonl --catalogue out/catalogue.jsonl --refs
out/refs.resolved.jsonl --faults out/faults.jsonl --rules results/rules.jsonl.gz --out out/lean --root Corpus`, then `sh tools/build_corpus.sh`. The generated Lean is not committed.

| What | Count |
|---|---:|
| Acts | 5,933 |
| Nodes (paragrafs, ledd, list items) | 349,268 |
| Lean modules | 210 structure, 455 reference (at most 400 each), 131 fault (at most 100 each), 220 rule (about 2,000 items each), 4 index |
| Generated Lean | 128 MB |
| References that resolve, checked by the kernel (`Ref.ok`) | 181,775 |
| References that miss, outcome checked by the kernel (`Miss.ok`) | 6,241 |
| Issues in `results/mechanical.csv` | 13,066 |
| Issues proved by Lean's kernel | 5,200 |
| Issues only recorded (basis `mechanical`) | 7,866 |
| Rules the generator placed, each on a node that exists (`Coverage.ok`) | 279,626 |
| § in force whose every node in force has an entry (`Coverage.complete`, `Coverage.tiles`) | 89,991 (91,507 counting a designation that occurs twice in an act as two; 84,137 with rules) |
| Theorems | 1,832: `ok` and `misses_ok` in each reference module, `ok` and `proved` in each fault module, `ok`, `complete` and `tiles` in each rule module |
| Axioms they use | `propext` only; the 660 rule theorems use none (no `sorry`, no `native_decide`) |
| Clean build, 4 modules at a time | 11 min 24 s; peak 6.4 GB for all Lean processes together, on an 18 GB Mac. The 12 December rebuild took 15 min 37 s, with other work running; its largest Lean process peaked at 4.4 GB. The 220 rule modules then took 14 min 33 s more, peak 4.2 GB for one process. |

The proved issues: 4,098 references to a § or ledd that is not there, 555 to a repealed §, 285 hjemmel to a repealed or
missing §, 14 to a § not yet in force, and 248 numbering faults (77 skipped, 2 duplicated, 169 ledd numbers off).
An issue is proved when its target is a § in the structure. A reference to a chapter or vedlegg is only recorded,
because the structure does not model them.

**Rules.** Every rule in `results/rules.jsonl.gz` is in Lean by its kind, on the node it names; its words stay in the
file. 1,752 rules named a node their § does not have and sit on the § instead, and 6,637 are in a § whose
designation occurs twice in its act and sit on the first copy in force; 10 sit on a node that is not in force. The
generator counts all three. Each § in force gets an entry for itself and each node in force (437,651 entries), in
parts of at most 400 nodes. The AI read 86,677 § (lover and sentrale forskrifter, not amending acts or embedded
instruments) and found no rule in 2,540; the export does not record those, so they are marked not read, like the
§ the AI did not read.

**What the kernel caught.** The first full build rejected 115 claims:

- 78 were the generator's fault: the claim sat on a ledd of a § that was repealed whole. It now sits on the §.
- 31 could not be proved: the target is a chapter or vedlegg, or a § the structure does not have. They are now
  `mechanical` and only recorded.
- 6 were false issues: a "skipped" number that is there. 4 were a § in another chapter; 2 were list items stored as
  1, 3, 2, 4. They are gone from the issue list.

**References.** Every reference that resolves is a `Ref` from the citing place to the cited one. `Ref.ok` holds when
the citing place exists and the cited act, § and ledd exist and are in force. Each reference module proves
`refs.all Ref.ok = true` by `decide +kernel`, so the kernel itself looks up all 181,775 places. Of the 195,299
references that resolve, the other 13,524 point to a chapter, which the structure does not model. References that miss
(a § or ledd not there, repealed, not yet in force) are a `Miss` with the same evidence a fault carries, so 6,241
outcomes are proved whether or not they became an issue.

The kernel rejected the first reference module. A check that does what `Ref.ok` does then found 1,259 references the
resolver had called `ok` wrongly. They were three resolver bugs, now fixed (counted by the first check each fails):

- 1,055 were "første ledd" written outside any §, read as a ledd of no §. They are `unresolved` now.
- 131 cited a "§" that is a section of §§ (`§2-5` holding `§2-5-1` …). The target is now that unit.
- 73 cited an act that is not in force yet. They are `future` now, which adds 9 low-confidence issues.

Two more modules failed on 7 references to a § that a future amending act adds. They are `future`, but the § is not in
the structure yet, so they are left out of Lean, like the 66 references to a whole act not yet in force. The 603 medium
issues and the 36 sent to Lovdata did not change.
