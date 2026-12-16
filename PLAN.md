# lean-norway-law: project plan

**Goal:** Norwegian law in force (lover and sentrale forskrifter) written in Lean 4, so a proof checker can show where the text fails: broken references, invalid hjemmel, numbering faults, outdated bodies, and logic faults.

**Done means:**
- `lake build` passes.
- `results/faults.csv` exists, and every fault quotes the words it rests on.
- A hand-checked sample shows what share of the faults are real.

**Status:** Phase 0 done on 2026-12-08. The numbers are in `REPORT.md`, the contract in `SCHEMA.md`, the test documents in `fixtures/`.

**Model:** [lexifina/lean-romania-law](https://github.com/lexifina/lean-romania-law) (CC0). Its kernel (about 570 lines) is the starting point.

---

## 0. Decisions before anything starts (yours)

| # | Decision | Recommendation |
|---|---|---|
| D1 | Coordinate with Lexifina? | Not needed: this is an independent open-source project, and their kernel is CC0. Optional: open a GitHub issue on lexifina/lean-romania-law to say a Norwegian version exists. |
| D2 | Scope | Laws and central regulations in force. Leave out local regulations, court decisions and EEA acts (they can come later). Lane A parses all 5,933 documents; lane D reads only lover and forskrifter. |
| D3 | Repo folder and name | A real folder, e.g. `~/Documents/lean-norway-law`. This scratch folder is not a git repo. |
| D4 | LLM budget for the reading layer | The corpus is about 24 million tokens of text (`REPORT.md`). A first reading plus a second reading of what it flags is roughly 2–3× that in input tokens. Price it for the model you choose. |
| D5 | Licence | CC0 for our code. Credit Lovdata (NLOD 2.0). The law text itself is free under åndsverkloven § 14. |

---

## Shape

```
            ┌─ A Structure parser ─────┐
Phase 0 ────┼─ B Reference parser ─────┼─► I1 Resolve + mechanical checks ─► MILESTONE 1 (Python CSV)
(serial)    └─ C Lean kernel + gen ────┘             │
                                                     ▼
            ┌─ D Reading pipeline (fixtures) ───► I2 Lean build, full corpus ─► MILESTONE 2 (proved)
 Wave 2 ────┤                                        │
            └─ E Outdated-body tables (human) ───────┤
                                                     ▼
                                   R Full reading run ─► 2nd reading ─► F Export ─► MILESTONE 3
```

- **Wave 1:** A, B and C run at the same time, 3 sessions.
- **Wave 2:** D and E start when Wave 1 is about half done. That keeps 4 or fewer sessions active at once.
- **Integration (I1, I2, R):** one owner, serial.

---

## Phase 0: the contract (serial, blocks everything): DONE 2026-12-08

1. **Repo:** `git init` in the chosen folder. Fork the Romanian kernel into `NoLaw/Kernel/`, add `lakefile.toml`, and pin Lean 4.35.
2. **Corpus measurement:** download `gjeldende-lover.tar.bz2` and `gjeldende-sentrale-forskrifter.tar.bz2` from `api.lovdata.no/v1/publicData`. Count acts, §, ledd and characters. Answer three questions:
   - Do repealed § stay in the XML ("(Opphevet ved …)")?
   - Are ledd marked up, or only paragraphs?
   - How are "not yet in force" provisions marked?
3. **`SCHEMA.md`:**
   - The location grammar: act ID (`lov/2005-06-17-62`), `kapittel-2A`, `§ 3-2 a`, `ledd-2/nr-3/bokstav-a`. Ledd are counted by position.
   - The status enum: in force, repealed, not yet in force, unknown.
   - Formats for `catalogue.jsonl`, `structure.jsonl`, `refs.jsonl`, `faults.jsonl` and `rules.jsonl`.
4. **`data/titles.jsonl`:** short titles and abbreviations mapped to Lovdata IDs ("forvaltningsloven", "fvl." → `lov/1967-02-10`). Lanes B and I1 both need it, so it belongs here.
5. **`fixtures/`:** 7 small documents covering nynorsk, numbered ledd, repealed and absent paragrafs, elided ledd, numeric chapters with `§N-M` and `nr.` lists, `Hjemmel:` headers, future paragrafs and ledd continuations, with the expected `structure.jsonl` for each (`fixtures/README.md`).

**Done when:** the fixtures validate against `SCHEMA.md`, the kernel fork compiles, and the corpus numbers are written into `REPORT.md`.

---

## Wave 1: three parallel lanes

Each lane is one Claude session in its own git worktree. It works against the fixtures only and owns only the files listed for it.

### A: Structure parser (about 2–4 days)
- **Owns:** `tools/parse_lovdata.py`, `tests/structure/`
- **Does:** turns Lovdata XML into `catalogue.jsonl` and `structure.jsonl`: act → del/kapittel → § → ledd → nr./bokstav, with a status for each. It handles inserted § ("§ 3-2 a"), "Kapittel 2 A", repealed § and partial commencement.
- **Done when:** output matches the hand-written fixture structure exactly, and the full corpus parses with zero crashes and a logged count of unparsed nodes.

### B: Reference parser (about 2–4 days)
- **Phase 0 finding:** Lovdata has already linked 243k references to their act and paragraf (how many are left unlinked is unknown until lane B measures it), and hjemmel is a structured header. Lane B's main work is the words after a link ("fjerde ledd bokstav a", "første punktum"), references with no link, and nynorsk forms ("forvaltningslova").
- **Owns:** `tools/refs_no.py`, `tests/refs/` (200 labelled strings)
- **Does:** turns text into raw references:
  - "§ 3-2 annet ledd bokstav a"
  - "første og annet ledd", "§§ 3-1 til 3-5"
  - "jf.", "denne lov", "loven her", "forrige ledd"
  - nynorsk: "fyrste/andre ledd", "lova her"
  - short titles via `titles.jsonl`
  - "lov 10. februar 1967 nr. …"
  - the `Hjemmel:` line in a forskrift's header
- **Done when:** ≥ 95 % exact match on the 200 labelled strings.

### C: Lean kernel and generator (about 2–3 days)
- **Owns:** `NoLaw/Kernel/*.lean`, `tools/gen_lean.py`
- **Does:**
  - Adapts the Romanian `Act`/`Art`/`Status`/`Loc` to Norwegian structure.
  - Adds the fault kinds `invalidHjemmel` (the cited basis is missing or repealed) and `refToRepealed`.
  - Writes the generator from JSONL to Lean.
- **Done when:** Lean generated from the fixtures builds, a planted dangling reference fails the build (mutation test), and there is no `sorry` or `native_decide`.

---

## Integration I1 → Milestone 1 (about 2–3 days, one owner)

Join B's raw references to A's structure and run the mechanical checks:

1. **Dangling reference:** the cited § does not exist.
2. **Reference to repealed:** the cited § is marked "(Opphevet)".
3. **Invalid hjemmel:** the forskrift's cited law or § is missing or repealed.
4. **Numbering faults:** duplicate §, skipped bokstav or nr.
5. **"Denne lov" to nowhere:** a reference to a chapter that doesn't exist.

**Milestone 1:** `results/mechanical.csv` for the whole corpus, in Python only. It's the first real result, about 1–2 weeks after Phase 0. Hand-check 50 rows against lovdata.no and record the precision.

---

## Wave 2 (starts once Wave 1 is about half done)

### D: Reading pipeline (about 4–6 days, plus human labelling)
- **Owns:** `tools/read/`, `prompts/`, `data/eval/`
- **Does:**
  - Prompts in Norwegian for rule extraction (`Norm`: plikt, forbud, adgang, kompetanse, rettighet, unntak, definisjon, straff, virkning).
  - Prompts for fault reading.
  - A second, independent reading that confirms each fault.
  - Triage that keeps a reference fault only if the text relies on the missing provision.
  - The runner is `tools/read/run.py`. It reads `OPENROUTER_API_KEY` and `OPENROUTER_MODEL` (default `meta/muse-ember-1.1:free`) from `.env` and rewrites `out/read/progress.json` as it goes (atomically: temp file, then `os.replace`), in the shape set out in the docstring of `tools/read/ui.py`. That page (`python3 tools/read/ui.py`) holds the key and shows the progress.
- **Done when:** precision and recall are measured on an eval set of about 100 hand-labelled §.
- **Wait for A before the full corpus run.** Fault locations depend on A's ledd positions, so running early means paying for the reading twice.

### E: Outdated-body tables (human-led, about 1–2 days)
- **Owns:** `data/tables/*.csv`
- **Does:** defunct ministries and directorates with dates (e.g. Sosial- og helsedirektoratet → Helsedirektoratet 2008; KMD → DFD 2024), county names from the 2020 mergers and the 2024 splits, and renamed bodies. Each row cites its source.
- **Done when:** each row is sourced, and E's check produces candidates on the fixtures.

### F: Export and results page (about 1–2 days; start once Milestone 1 exists)
- **Owns:** `tools/export_results.py`, `results/`
- **Does:** CSV, JSONL, SQLite and Parquet exports, plus `results/index.html` with search and the logic faults highlighted.

---

## Integration I2 → Milestone 2 (about 2–3 days)
- Generate Lean for the full corpus and run `lake build` in batches.
- **Milestone 2:** every mechanical fault that the structure alone can prove becomes a theorem checked by Lean's kernel.
  Done 2026-12-08: 5,453 issues proved, the whole corpus builds in about 4 minutes (REPORT.md).
  2026-12-09: the 181,308 references that resolve to a § or ledd are in too, each checked by the kernel (`Ref.ok`);
  a clean build now takes 11 min 24 s.

## R: Full reading run → Milestone 3 (length set by the budget from D4)
- Run D over every § in force, batched by act. Batches can run in parallel.
- Run the second reading, then triage, regenerate the Lean, and run F's export.
- **Milestone 3:** the full fault list with `basis` = proved, mechanical or reading, and `REPORT.md` with precision figures.

## K: Rules that clash, Lean-first, a test on one ministry (revised 2026-12-15)

**Question.** Which rules in force cannot both be obeyed, and which one prevails? The AI only translates; Lean decides.
The trust that is left sits in the translation of each rule, which a person can read, not in an AI's judgment.

**Area.** Kommunal- og distriktsdepartementet: 175 acts and about 2,900 § in force, among them plan- og
bygningsloven, TEK17 and byggesaksforskriften. It ties in with the building pilot (lean-norway-bygg).

**Steps** (the AI's work is AI-checked; no person labels anything before step 6):
0. **Clean-up.** Done by `tools/export_rules.py`: 1,136 rules whose quote sits in exactly one other § were moved there.
1. **Rules.** This ministry's plikt, forbud, adgang and rettighet from `results/rules.jsonl.gz` (on the Mac, where
   `out/catalogue.jsonl` says which ministry owns an act).
2. **A rule language in Lean** (`NoLaw/Kernel/Deontic.lean`, done): a party must, must not or may do an action, with a
   number in a span, under facts, exceptions and conditions on quantities. Lean defines when a rule applies, when
   conduct obeys it, a clash, a permission against a ban, lex superior, specialis and posterior, and proves the checks
   sound once, with no axioms beyond Lean's standard three.
3. **Translate** (`tools/read/formal.py`, `prompts/formell.md`): each rule with its § into formal form (SCHEMA.md 9).
   Every value must come with words from the §; a row whose words are not in the § is left out.
4. **Merge** (`tools/read/merge.py`, `prompts/samme.md`): phrases that mean the same party, action, fact or quantity.
   Vectors from a free local model propose pairs, the free model judges them (in doubt: no), and every merge is a row of
   `merges.jsonl` that Lean shows as data (`NoLaw.D.merged`). Needs the owner's OK for a one-time download of about
   0.5 GB.
5. **Lean decides** (`tools/gen_lean.py --formal --merges --findings`, done): rules grouped by party and action (the
   grouping is proved to miss no pair), every pair in a group classified, and each module's `report` theorem states
   the findings, which the kernel recomputes. A finding that is wrong or left out fails the build.
6. **Check the translations.** Claude reads, blind, the translations behind every finding and a random 150 of the rest:
   is each faithful to the Norwegian? It also counts the clashes the merging step lost, on a sample. Then the owner or a
   Norwegian lawyer reads the top 10–20 findings.
7. **Report.** `out/report/conflicts-kdd.md` (local): proved clashes per 1,000 rules, translation accuracy, the best
   examples, and a go/no-go for all ministries. Nothing is published or sent before the owner says so.

**What a finding means.** "If these two translations are right, there is a situation where both rules apply and no
conduct obeys both" (`DNorm.clash_sound`), or "one allows what the other forbids" (`permits_sound`), plus which rule
prevails and why. Lean cannot read Norwegian, judge that two phrasings mean the same, or know unwritten exceptions,
the purpose of a law or court practice; vague words stay opaque facts. A clash between two parties' duties is not
modelled, and `later` uses the act's date, not the date the § was last amended.

**Done when** the report says how many proved clashes the method finds per 1,000 rules, and how often the translations
behind them are faithful.

---

## Human work (needs a Norwegian reader)

| Task | When | Time |
|---|---|---|
| Label 200 reference strings for B | Phase 0 / early Wave 1 | about 2 h |
| Label 100 § for D's eval set | Wave 2 | about 4 h |
| Source the tables in E | Wave 2 | about 1 day |
| Hand-check 50 faults per milestone | M1, M2, M3 | about 2 h each |

---

## Known ceilings

- **No repealed acts before 2001 in the open data.** A reference to one shows as `notInCorpus`, not `repealed`.
- **Court decisions** are not in the open data. Norway has no counterpart to the US "held unconstitutional" layer.
- **Reading faults see one § at a time.** A term "undefined" in one § may be defined elsewhere in the chapter, so second readings must see the chapter's definitions.
- **EEA references** to EU acts are left unchecked in v1.

## Reuse and licences

| Source | Licence | Use |
|---|---|---|
| lexifina/lean-romania-law | CC0 | Fork the kernel and copy the pipeline shape |
| dnomade/jusslos | MIT | May use its JSON or code to speed up lane A |
| bartoszkobylinski/lovspor | **AGPL-3.0** | Read for ideas only. Copying code would make the repo AGPL. |
| HNygard/open-norwegian-law | no licence | Read only |
| Lovdata public data | NLOD 2.0 | Credit in the README |

## Running lanes in parallel

- Each lane gets its own Claude session in its own worktree, branching from the Phase 0 commit.
- Lanes never edit `SCHEMA.md`, `fixtures/` or `titles.jsonl`. A schema change goes to the integration owner, who updates the contract and rebases the lanes.
- Each lane merges when its done check passes on the fixtures.
