# Eval set for the reading pipeline (lane D)

**AI-checked: labelled by Claude, not by a human.** No person has labelled or spot-checked these 100 §.

## Files

| File | What it is |
|---|---|
| `items.jsonl`, `items.md` | the 100 § as the pipeline sees them (path tags, act title, the act's definition §), drawn by `python3 tools/read/eval.py sample` with a fixed seed |
| `GUIDE.md` | the labelling guide: the issue kinds in scope, the facts as of 2026-12-08, the output format |
| `labels_a.jsonl`, `labels_b.jsonl` | two blind labellers, each alone; neither saw the prompts, the pipeline's output or the other's labels |
| `gold.jsonl` | the adjudicator's labels: it read both label files and the § (never the pipeline's output) and decided each issue |
| `pipeline.jsonl` | what the pipeline found in these § (first reading, and the second reading's verdict on each) |
| `RESULTS.md` | precision and recall, written by `python3 tools/read/eval.py score` |

## The sample

| Stratum | § | Drawn from |
|---|---:|---|
| random | 50 | any § in scope (at most 8,000 characters) |
| outdated | 25 | § naming a body or county that a regex lists as gone (`eval.py` `OUTDATED`) |
| deadline | 15 | § with "innen/senest/før/fram til … 2025" or earlier |
| dense | 10 | long § with four or more § references |

One § per act. Most § have no issue, so a purely random set would hold too few issues to say anything about recall.
The strata are scored apart, and the random stratum alone is the fair estimate for the corpus.

## Scope

The kinds in `GUIDE.md`: wording, logic and outdated issues, and `wrongReference`. Dangling references, references to
repealed provisions and numbering faults are left out: they are mechanical checks (lanes B and I1), not reading.

## How the pipeline is run on it

At production size: the 100 § are grouped into batches of 20, and each batch is filled with the § around them in their
acts up to `READ_CHARS`, so the model reads as much text per request as in the full run. Only the 100 labelled § are
scored; issues the pipeline finds in the filler are ignored.

## Match rule (fixed before scoring)

A pipeline issue matches a gold issue when they sit in the same § (same item), are of the same family (wording,
logic, outdated, reference), and their quotes overlap: after folding case, quote marks and spacing, one contains the
other, or they share at least half the words of the shorter one. Each gold issue matches at most one pipeline issue.

- Precision = matched pipeline issues / pipeline issues in the 100 §.
- Recall = matched gold issues / gold issues.
- Both are given for the first reading alone (`flagged`) and after the second reading (`confirmed`), and per stratum,
  with raw counts, because n is small.

## Results, 2026-12-08 (model `meta/muse-ember-1.1:free`, prompts as committed)

Full tables: `RESULTS.md`. After the second reading, on the 100 §:

- **Precision 95 %** (21 of 22 issues it reported are in gold). The one false alarm (E037) calls a grading sentence
  incomplete.
- **Recall 58 %** (21 of 36) under the strict one-to-one rule above; **69 %** if one reported issue may cover several
  gold issues in the same words. The difference is county lists: E060 names four old counties and the pipeline reports
  them as one issue quoting all four.
- **Precision rests almost entirely on outdated names.** Of the 22 issues reported after the second reading, 19 are
  outdated body or county names (all right), 1 a passed deadline (right), 1 a wrong reference (right) and 1 a wording
  issue (wrong). Precision on wording and logic issues is therefore unmeasured (n = 1, 0 right), and their recall is 0
  of 6. In the full run that matters: in the 475-§ test run, 20 of the 36 confirmed issues were wording or logic.
- **By family:** outdated body and county names 23 of 24 found; passed deadlines 1 of 5; logic 0 of 3; wording 0 of 3;
  wrong reference 1 of 1. The pipeline is reliable on outdated names and weak on subtle slips in long §
  (E092's 7 500 kg overlap, E094's fine of kr 4500, E100's "Spitsbergestraktaten") and on spent transitional dates.
- **The second reading** removed 2 of 24 flagged issues: one false alarm (precision 92 % → 95 %) and one real passed
  deadline (E087, which it took for a transitional rule).
- **Random stratum** (the fair corpus estimate, small n): 3 gold issues, 2 reported, 1 right.

**Side test, smaller batches:** the same 100 § read in batches of about 30k characters instead of 150k gave precision
88 % and recall 64 % (67 % lenient), within the noise of n = 36, for about three times as many first-reading requests.
The batch size stays at 150k. Output: `pipeline_30k.jsonl`.

## Rule extraction, 2026-12-12

The same 100 § were used to measure rule extraction (`prompts/regler.md`), against gold rules written by two blind
Claude labellers and an adjudicator under `RULES_GUIDE.md`. Results, the prompt test and the full-run estimate are in
`RULES.md`. Files: `rules_a.jsonl`, `rules_b.jsonl`, `rules_gold.jsonl`, `rules_model.jsonl` (the prompt as it was),
`rules_model_v2.jsonl` (the prompt with the splitting conventions), `rules_judged.jsonl` (the judges' ratings).
