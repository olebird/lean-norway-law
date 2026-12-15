# lean-norway-law

This project takes Norwegian law in force (lover and sentrale forskrifter) from the official open data of Norwegian law and writes it in
Lean 4, a programming language with a proof checker. Python tools read every act, find the references in it, and
look each one up. Where a reference points at nothing, the tools list an issue. Lean's kernel, a small program that
checks every proof, then checks 181,775 references and 5,200 of the issues against the data. It is an independent
open-source project.

The numbers below are as of 12 December 2026, from the open data fetched on 8 December 2026: 5,933 documents
with 95,788 paragrafs (§§) ([REPORT.md](REPORT.md)).

## What it found

[results/mechanical.csv](results/mechanical.csv) lists **13,066 issues**. Each has a `confidence`: how likely it is an
error that needs fixing.

| Level | Issues | What it means |
|---|---:|---|
| `high` | 2 | A § numbered twice in the same act. |
| `medium` | 520 | A reference to a §, ledd (subsection) or list item that the tools cannot find in the cited act. This is the kind of error that needs fixing. It needs reading: many are the tools' misreading. |
| `low` | 12,544 | Unlikely to be an error that needs fixing. Among them are 2,546 hjemmel issues and 579 references to a repealed provision. |

**What the publisher said.** On 8 December 2026 the project sent the publisher of the data 36 issues. The publisher
replied on 10 December and confirmed that these reference errors are real. It also said that two kinds need no fix:

- A reference to a repealed provision does not have to be fixed.
- The hjemmel field (the legal basis a forskrift is made under) keeps the hjemmel from when the act was made, plus any
  added later. A hjemmel that has since been repealed or renumbered is not necessarily an error.

So every hjemmel issue and every reference to a repealed provision is `low`, with the reason in the `note` column.
They are still mostly true.

Over half of the low issues (7,158, hjemmel issues included) point at a document that is not in the open data:
`found` is `notInCorpus`. That is, for example, an act repealed before 2001 or an EU act ([SCHEMA.md](SCHEMA.md),
section 6). The CSV calls it "a law that is not in force". An issue is also low when it sits where old §§ are named
on purpose, such as transition and commencement text. [SCHEMA.md](SCHEMA.md) section 7 has the full list.

**How many are real (AI-checked).** No person has checked these figures. Claude agents read random samples against
the source XML ([results/precision.md](results/precision.md), verdicts in [results/checks/](results/checks/)):

- Medium kind (a cited §, ledd or item missing): 17 of 52 real, about a third (95% range 22–46%).
- Hjemmel and repealed issues together: 39 of 48 true, 81% (95% range 68–90%).

On 9 December a free AI model read all 603 medium issues of that day twice, with two different prompts
([results/medium-checked.csv](results/medium-checked.csv)). Both readings said real for 198 (confirmed), one did for
64 (split), and neither did for 341 (rejected). Parser fixes on 12 December removed 83 of them, mostly rejected ones:
of the 520 medium issues now, 194 are confirmed, 55 split, 266 rejected and 5 not read yet. On issues Claude had checked, 15 of 16 confirmed ones were real. That
test set has more real issues than the medium list as a whole, so on the whole list expect roughly 8 to 9 of 10
confirmed issues to be real. Requiring both readings also misses about a third of the real ones (9 of 24). 7 of the
36 issues sent to the publisher are medium, and the model confirmed all 7.

## Reading `results/mechanical.csv`

One row per issue. High first, then medium, then low.

| Column | What |
|---|---|
| `id` | The issue's id. It stays the same from run to run ([SCHEMA.md](SCHEMA.md), section 7). |
| `issue` | The kind of issue in plain words, such as "Refers to a § that does not exist". |
| `confidence` | `high`, `medium` or `low`, as above ([SCHEMA.md](SCHEMA.md), section 7). |
| `act` | The official id for the act the issue is in, such as `forskrift/1983-10-20-1580`. |
| `act_title` | That act's title. |
| `where` | The § and the place in it, such as `§8 ledd-4`. Blank when the words sit outside any §. |
| `quote` | The exact words the issue rests on. |
| `points_to` | What the words were read as: act, chapter, § and place, such as `forskrift/1983-10-20-1580 §10 ledd-6`. |
| `found` | What the tools found there: `missingPara` (no such §), `missingSub` (no such ledd or item), `repealed`, `notInCorpus` and others ([SCHEMA.md](SCHEMA.md), section 6). Blank for numbering issues. |
| `lovdata` | A link to the act's official web page, at the § where the issue is. It links to the citing text, not the target. |
| `note` | Why the issue has its confidence, or what was found. |

To see only the issues most likely to need fixing, open the file in a spreadsheet and filter `confidence` on `high`
and `medium`. In Python:

```python
import csv
rows = list(csv.DictReader(open("results/mechanical.csv", encoding="utf-8")))
medium = [r for r in rows if r["confidence"] == "medium"]
print(len(medium))  # 520
```

`results/medium-checked.csv` has the same `id`. Its `result` column says confirmed, split or rejected, and the
`first_reason` and `second_reason` columns give the model's reasons.

## The rules in each § (AI-extracted)

[results/rules.jsonl.gz](results/rules.jsonl.gz) holds **279,626 rules** from all 88,091 § in force, one JSON line
each: the kind of norm (duty, prohibition, permission, power, right, exception, definition, penalty, effect), who,
what, conditions, exceptions and the exact words it comes from ([SCHEMA.md](SCHEMA.md), section 8). A free AI model
wrote them on 12 December 2026, from the data fetched on 8 December.

**AI-checked, not checked by a person.** On a sample of 100 § with the first prompt, 96 % of the model's rules were
right and they covered 88 % of what the § say; the rules are coarse, about one per ledd. The full run used a fixed
prompt that names the kind of norm right more often (90 % instead of 84 % on the sample), and Claude found 19 real
norms in 20 random rules from it. `who` is empty in about a fifth of the rules.

In Lean, each rule is known by its kind and its place. The generator places all 279,626; Lean proves that each one
sits on a § or ledd that exists, and that every § in force has an entry for each of its nodes in force. Lean does
not check what a rule says.

## What Lean proves, and what it does not

Lean checks the tools' reading against the data. It does not check that the tools read the text right.

What the kernel checks ([REPORT.md](REPORT.md)):

- **181,775 references that resolve.** For each, the citing place exists, and the cited act, § and ledd exist and are
  in force.
- **6,241 references that miss.** For each, the cited §, ledd or item is missing, repealed or not yet in force, as
  the tools said.
- **Where the rules sit.** Each rule the generator placed (all 279,626) sits on a node that exists. Every node in
  force of the 89,991 § in force has an entry, marked read when the AI found rules in its § (84,137 §).
- **5,200 of the 13,066 issues.** The other 7,866 are only recorded. Nearly all of them point at a document outside
  the open data or at a chapter or annex, which the structure does not model.
- The proofs use one standard axiom (`propext`), with no `sorry` and no `native_decide`.

This has caught real bugs. The kernel rejected 115 claims in the first full build. A check that does what the kernel
does then found 1,259 references the tools had wrongly called fine, from three bugs that are now fixed.

What it does not show:

- **That the words were read right.** The structure Lean checks against comes from the same tools. If the tools read
  "§ 6-10" (meaning §§ 6 to 10) as one § that does not exist, Lean proves that § is missing. That is true about the
  reading and wrong about the law.
- **That the structure is complete.** It does not hold paragraphs inside a list item, rows of a table, chapters or
  annexes.
- **That an issue needs fixing.** That is a legal judgement, as the publisher's answer on hjemmel shows.

So "proved" does not mean "a real error". The 5,200 proved issues include 4,098 references to a § or ledd that is not
there, and AI checks found that kind real about a third of the time. That is why the medium issues get a second check
by AI reading.

## How it works

1. **Fetch.** [tools/fetch_corpus.sh](tools/fetch_corpus.sh) downloads the open data: laws and central
   regulations in force.
2. **Structure.** [tools/parse_lovdata.py](tools/parse_lovdata.py) reads each act's XML into rows: §§, ledd and list
   items, each in force, repealed or not yet in force.
3. **References.** [tools/refs_no.py](tools/refs_no.py) finds the references: the links in the markup, plain text such as
   "§ 3 første ledd", and the hjemmel header.
4. **Resolve and check.** [tools/resolve.py](tools/resolve.py) looks up each reference in the structure, checks the
   numbering, and writes [results/mechanical.csv](results/mechanical.csv) with a confidence for each issue.
   [tools/ages.py](tools/ages.py) adds [results/ages.csv](results/ages.csv): since when the § around each issue has
   stood unchanged, from the change notes in the data.
5. **Lean.** [tools/gen_lean.py](tools/gen_lean.py) writes the structure, references and issues as Lean, and
   [tools/build_corpus.sh](tools/build_corpus.sh) builds them. The kernel in [NoLaw/Kernel/](NoLaw/Kernel/) checks
   each one.
6. **AI reading.** [tools/read/check.py](tools/read/check.py) gives each medium issue to a free model twice and writes
   [results/medium-checked.csv](results/medium-checked.csv).
7. **Rules.** A free model reads every § and writes its rules;
   [tools/export_rules.py](tools/export_rules.py) writes [results/rules.jsonl.gz](results/rules.jsonl.gz), and
   `gen_lean.py --rules` puts them in Lean.
8. **AI checks of the list.** Claude agents read random samples against the source XML. The results are in
   [results/precision.md](results/precision.md).

More detail:

- [PLAN.md](PLAN.md): how the work is organised.
- [SCHEMA.md](SCHEMA.md): the data formats the tools share.
- [REPORT.md](REPORT.md): corpus numbers, what the source markup gives, and the whole corpus in Lean.
- [fixtures/](fixtures/): seven documents with their expected structure.
- `data/titles.jsonl`: short titles and abbreviations mapped to official act ids.
- [CONTRIBUTING.md](CONTRIBUTING.md): how to run the checks and send changes.

## Run

```sh
tools/fetch_corpus.sh                       # open data into corpus/ (not committed)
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

The code and the schema are CC0 1.0 (see `LICENSE`). The source data in `fixtures/xml/`, `data/titles.jsonl` and the
quotes in `results/` is not covered by `LICENSE`. Laws and regulations themselves are not protected by copyright
(åndsverkloven § 14). This project has changed the data's form (parsed, restructured and written as Lean).

Contains data under the [Norwegian Licence for Open Government Data (NLOD) 2.0](https://data.norge.no/nlod/no/2.0)
made available by Lovdata ([source](https://api.lovdata.no/)).

The Lean kernel in `NoLaw/Kernel/` is forked from
[lexifina/lean-romania-law](https://github.com/lexifina/lean-romania-law) (CC0).
