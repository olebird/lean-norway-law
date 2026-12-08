# How many of the issues are real

**AI-checked.** No person has checked these numbers. Each check takes 50 issues at random from the high-confidence
part of [mechanical.csv](mechanical.csv). An AI agent reads every one against Lovdata's XML and says whether it is
real, not an issue (the text is fine; the tool missed something), or misread (the tool read the words wrong). The
agent never sees the tool's own structure. Each check uses fresh issues, so the fixes made after one check are
measured by the next. The verdicts, with the reason for each, are in [checks/](checks/).

## Latest: code 91ffa16, 8 December 2026

**60% real (30 of 50).** At 95%, the true share lies between 46% and 72%. In 2 of the 30 real ones the tool
linked the cite to the wrong act, though the cited § is gone either way. Counted strictly, it is 56% (28 of 50).

| Issue | Real | Not an issue | Misread |
|---|---|---|---|
| Legal basis (hjemmel) is a repealed provision | 7 | 1 | 0 |
| Legal basis (hjemmel) is a § that does not exist | 3 | 1 | 0 |
| Refers to a repealed provision | 10 | 4 | 1 |
| Refers to a § that does not exist | 5 | 0 | 2 |
| Refers to a ledd, number or letter that does not exist | 5 | 1 | 10 |

- **Hjemmel issues are the strongest: 10 of 12 are real.**
- **"Ledd, number or letter" is the weakest: 5 of 16.** Half of the misreads cite the regulation's own §, which the
  parser took as the law's § with the same number ("§ 29 annet ledd nr. 18" in varemerkeforskriften).
- **"Not an issue" is mostly old §§ named on purpose.** These are rate rules for a past income year, transitional
  rules, and §§ that lapse by design.

The low-confidence rows have not been checked. They need reading before anyone acts on them.

## Earlier checks

| Code | Real | Range (95%) | What changed after it |
|---|---|---|---|
| 9371aec | 36% (18/50) | 24–50% | repeal and transition text, annexes, "nr." as a numbered ledd, ledd numbering go low |
| 774e862 | 42% (21/50) | 29–56% | numbered ledd "12.", lists split by a paragraph, own-§ and transition-act downgrades |
| 91ffa16 | 60% (30/50) | 46–72% | (latest) |
