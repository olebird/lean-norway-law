# Rule extraction: eval on the 100 § (AI-checked)

**AI-checked.** The gold rules were written by Claude: two labellers worked blind and alone, then an adjudicator
settled the differences. Claude judges rated the model's fields. No human labelled or spot-checked any of it.

## What was run

- **Model.** `meta/muse-ember-1.1:free` on OpenRouter, rule extraction only (`prompts/regler.md`). The model ran
  with `READ_STAGES=regler`, `READ_OUT=out/read-sample` and a `READ_SCOPE` file listing the 100 § keys.
- **Items.** The 100 § of `items.jsonl`, one § from each of 100 acts, so one run covers a broad spread of acts.
- **Cost.** 2 requests (80 § and 20 §), 96 seconds, 80k tokens in and 42k out. Nothing was skipped and no answer
  was cut off. The v2 prompt test below took 2 more requests and 145 seconds: 4 requests in all.
- **Gold.** Two labellers (`rules_a.jsonl` with 491 norms, `rules_b.jsonl` with 498) followed `RULES_GUIDE.md`. Its
  kinds come from the prompt; its splitting conventions settle what the prompt leaves open. The adjudicator wrote
  `rules_gold.jsonl` with 498 norms.
- **Agreement.** A and B agree closely. With B as the reference, 100 % of A's norms pair with one of B's and 98 % of
  B's are found; 97 % and 96 % also match the kind. Each labeller agrees 98–100 % with the gold. The gold is
  therefore stable, but labellers from the same model family may share blind spots.
- **Matching.** `eval.py rules` pairs rules one-to-one within a §, in this order:
  1. same kind and overlapping quotes;
  2. same kind on the same line;
  3. any kind with overlapping quotes.
- **Judging.** `eval.py rules-pairs` writes the pairs for four Claude judges, whose answers are in
  `rules_judged.jsonl`. The judges rated who, what, conditions and exceptions, and classed every unpaired rule. They
  marked 11 of the 334 pairs as not the same norm; those are left out of the judged numbers.

## Results for the prompt as it was (v1)

| | Precision | Recall |
|---|---:|---:|
| Found, kind aside (mechanical) | 99 % (334 of 337) | 67 % (334 of 498) |
| Found, with the right kind (mechanical) | 84 % | 57 % |
| **Content (judged)** | **96 %** (324 of 337) | **88 %** (436 of 498) |

Content recall counts a gold norm as found when a broader model rule states it along with other content. That
happened 113 times. 51 gold norms were truly missed: 34 plikt, 8 definisjon, and 9 of other kinds. Of the model's
rules, 2 are not norms (a bare reference, a pointer to an annex) and 1 is a real norm the gold lacks.

The 11 pairs the judges rejected count as wrong on both sides, which is why the figures don't add up: 436 found plus
51 missed is 487 of 498, and 324 right is 13 short of 337 with only 2 non-norms. The judges' notes say most of these
11 are correct rules matched to the wrong gold norm (E001, E052, E077, E084, E093). So 96 % and 88 % are lower
bounds.

By kind, with the right kind required (mechanical):

| Kind | Model | Gold | Right | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| plikt | 107 | 216 | 105 | 98 % | 49 % |
| forbud | 28 | 36 | 26 | 93 % | 72 % |
| adgang | 23 | 28 | 15 | 65 % | 54 % |
| kompetanse | 56 | 77 | 51 | 91 % | 66 % |
| rettighet | 9 | 13 | 7 | 78 % | 54 % |
| unntak | 20 | 30 | 18 | 90 % | 60 % |
| definisjon | 33 | 49 | 31 | 94 % | 63 % |
| straff (n < 5 from the model) | 2 | 9 | 2 | – | – |
| virkning | 59 | 40 | 29 | 49 % | 72 % |

There are too few straff and rettighet cases for a percentage to mean much. Six of the nine gold straff norms are in
one § (E096, loss of the right to drive). Where the kinds in a pair differ, the judges found the model's kind wrong
27 times and defensible 21 times. The largest confusions:
- gold plikt became virkning 14 times;
- gold kompetanse became adgang 7 times;
- gold definisjon became virkning 5 times.

Fields of the 323 paired rules (judged):

| Field | Right | Partial | Wrong |
|---|---:|---:|---:|
| who | 237 (73 %) | 70 | 16 |
| what | 306 (95 %) | 17 | 0 |
| conditions | 293 (91 %) | 30 | 0 |
| exceptions | 306 (95 %) | 16 | 1 |

**Quotes.** 336 of 337 are exact substrings of their own §. The other one turns nynorsk into bokmål ("eit" became
"et", E006). No quote came from the definitions shown with a § or from another § in the batch.

## The most common mistakes

1. **One rule per ledd.** The model wrote exactly one rule for 289 of the 311 lines that have rules. Ledd that hold
   two or more norms are merged into one rule. This is most of the recall gap (113 merged norms), and it is a matter
   of granularity, not lost content. The prompt asked for this in effect, with "Hold hvert felt kort: svaret blir
   langt …" and no rule on splitting. **Partly fixable by the prompt:** v2 below splits more but still merges.
2. **Prescriptive present and passive read as `virkning`.** Examples: "dekkes av staten", "reguleres årlig",
   "tas til inntekt". The old prompt did not say that these are duties. **Fixed by the prompt:** virkning precision
   went from 49 % to 89 % in v2.
3. **Passive "kan" for an authority read as `adgang`.** Examples: "kan ansettes", "kan utstedes", "kan få tilbud om
   plass", where the gold has `kompetanse`. **Mostly fixed by the prompt:** 7 cases became 5.
4. **`who` left empty for passive duties.** 70 partial and 16 wrong, mostly where the text implies the party
   without naming it. **Not tested.** A line asking for the implied party ("søkeren", "departementet") would likely
   help.
5. **Truly missed norms (51), mostly procedure steps in long §.** For example, the steps of a disputas in E001 and
   the steps for grades in E037. These are the hardest; splitting (1) should recover part of them.

## The prompt test (v2)

`prompts/regler.md` now gives the splitting conventions in Norwegian: one norm per legal consequence, how to handle
lists and exceptions, prescriptive present as plikt, kompetanse in the passive, sanctions, rettighet, virkeområde, and
quotes left unchanged in nynorsk. v2 was run on the same 100 § to `out/read-sample-v2/` (`rules_model_v2.jsonl`).

**These numbers are optimistic.** v2 was tuned on the same sample, and only the mechanical numbers were measured (no
judges).

| | v1 | v2 |
|---|---:|---:|
| Rules | 337 | 374 |
| Found, kind aside: precision / recall | 99 % / 67 % | 98 % / 73 % |
| Right kind: precision / recall | 84 % / 57 % | 90 % / 67 % |
| virkning precision | 49 % | 89 % |
| plikt recall | 49 % | 63 % |
| Lines where gold has 2+ norms and the model wrote 1 | 87 | 67 |
| Exact quotes | 336 of 337 | 373 of 374 |
| Output tokens (2 requests) | 42k | 42k |

v2's 9 rules without a gold partner include no duplicates:
- 4 split a list of conditions into one norm per item (E048, E100), against the list convention;
- 1 is the annex pointer v1 also wrote;
- 4 look like real norms.

v2 costs no more output. The 80 § batch came to 29k output tokens, well under the 64k cap, so the batch size can stay
at 80k characters.

## Full run estimate (rules only, v2 prompt)

- **Size.** 88,091 § and 66M rendered characters pack into **888 requests** at 80k characters each (counted with
  `run.pack`).
- **Time per request.** The two 80 § requests took 62 s and 102 s, at 29–33k output tokens. Full-run batches carry
  less context than this sample, whose 80 acts brought 130k characters of definitions.
- **Total time.** `run.py` sends one request at a time, so the wait for each answer sets the pace, not the 20-a-minute
  limit. That gives about 15–25 hours.
- **Daily cap.** 888 requests fit in one day's cap of 1,000 only if the key is used for nothing else that day. A stop
  at the cap is safe: Start goes on the next day from where it stopped.
- **Answer: 1–2 days.** The full pipeline (first reading, second reading and rules) needs about 1,780 requests, which
  is 2 days of the cap or more.

## The full run, 2026-12-12 (rules only, v2 prompt, `READ_PARALLEL=10`)

- **Output.** `out/read-rules/` in the lane D worktree. It is gitignored and not in Lean yet: `gen_lean.py` has no
  rules code.
- **Time and cost.** 09:41 to 12:28, 2 h 46 min. 916 requests: 88,091 § in 888 batches, plus 70 answers the provider
  dropped mid-way, which were asked again. 24M tokens in, 32M out, $0.
- **Errors.** No 429, and no answer cut off at max_tokens. 7 transient 502, 503 and 504 errors were retried.
- **§.** All 88,091 § done, none skipped or failed. 2,578 have no rules, which is expected for formål §, headings and
  repealed text.
- **Rules.** 279,626 in all, about 3.2 per §.

| Kind | Rules |
|---|---:|
| plikt | 122,688 |
| kompetanse | 41,651 |
| definisjon | 29,771 |
| virkning | 26,358 |
| adgang | 22,114 |
| forbud | 15,511 |
| rettighet | 10,186 |
| unntak | 8,129 |
| straff | 3,218 |

- **Quotes** (checked on every rule):
  - 275,278 (98.4 %) are exact and 34 differ only in quote marks or case.
  - 3,125 (1.1 %) are reworded.
  - 1,189 (0.4 %) are found in another § of the same act. The rule was attached to the wrong §, so match the quote
    to move it back.
- **who** is empty in 62,665 rules (22 %).
- **Spot check** of 20 random rules (AI-checked, `rules_full_spot.jsonl`):

| Field | Result |
|---|---|
| real norm | 19 of 20 (one formål § read as definisjon) |
| kind | 17 right, 1 defensible, 2 wrong |
| who | 13 right, 5 partial, 2 wrong (names the object, not the implied party) |
| what | 18 right, 2 partial |
| conditions | 15 right, 4 partial, 1 wrong |
| exceptions | 19 right, 1 wrong |
| quote exact | 20 of 20 |
| path right | 20 of 20 |

## Recommendation

**Go, rules only, with the v2 prompt.** It is a separate commit on the branch, so it is easy to read or revert.

- **Precise.** v1 was 96 % right on content and copied its quotes exactly.
- **Coarse.** Rules come out at about one per ledd, which the gold splits further. Most of what is merged is still
  stated in the broader rule.
- **v2 is better.** It fixed the clearest kind mistakes at no extra cost.
- **Left open.** Merging is only partly fixed, and `who` is empty for passive duties. Neither blocks a first full run.
  A later re-run of only the dense § costs little next to the 888 requests.

Starting the full run is stage R and needs the user's go.

## Caveats

- **Kinds and conventions.** The labellers followed `RULES_GUIDE.md`, which spells out conventions the v1 prompt
  lacked. Part of v1's kind and recall gap is the model not being told, rather than misreading. The judged content
  numbers are the fairer measure of reading.
- **Not like a full run.** Single § from 100 acts is harder than a full run's runs of § from the same act, with more
  switching between acts and much more KONTEKST.
- **Mechanical pairing.** It erred on 11 of 334 pairs. The judged numbers leave those out; the mechanical numbers
  keep them.

## Reproduce

```bash
python3 tools/read/eval.py check data/eval/rules_gold.jsonl
python3 tools/read/eval.py rules                                         # v1 tables and the judged numbers
python3 tools/read/eval.py rules rules_model_v2.jsonl rules_gold.jsonl   # v2
python3 tools/read/eval.py rules rules_a.jsonl rules_b.jsonl             # labeller agreement
```
