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
