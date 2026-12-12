# How many of the issues are real

**AI-checked.** No person has checked these numbers. Each check below took 50 issues at random from the high-confidence
part of [mechanical.csv](mechanical.csv), as it was at the time. An AI agent reads every one against Lovdata's XML and says whether it is
real, not an issue (the text is fine; the tool missed something), or misread (the tool read the words wrong). The
agent never sees the tool's own structure. Each check uses fresh issues, so the fixes made after one check are
measured by the next. The verdicts, with the reason for each, are in [checks/](checks/).

## Latest: code f7c9ec9 (lane B's parser fixes merged), 8 December 2026

**52% real (26 of 50).** At 95%, the true share lies between 39% and 65%. That is no measurable change from the
check before (60%, 46–72%): the parser fixes removed 24 of the 25 misreads found earlier and kept all 51 real
issues, but this fresh sample found new kinds of misreads.

| Issue | Real | Not an issue | Misread |
|---|---|---|---|
| Legal basis (hjemmel) is a repealed provision | 11 | 1 | 0 |
| Legal basis (hjemmel) is a § that does not exist | 1 | 0 | 0 |
| Refers to a repealed provision | 7 | 1 | 0 |
| Refers to a § that does not exist | 2 | 0 | 8 |
| Refers to a ledd, number or letter that does not exist | 5 | 9 | 5 |

## Lovdata's answer, 10 December 2026

Lovdata read the 36 issues sent on 8 December and confirmed they are real. Two kinds do not need fixing, though:

- **A reference to a repealed provision** does not have to be fixed.
- **The hjemmel field** keeps the hjemmel from when the act was made, plus any added later. A hjemmel that has since
  been repealed or renumbered is not necessarily an error.

So `confidence` now says how likely an issue is an error that needs fixing. Hjemmel issues and references to a
repealed provision are `low`, with Lovdata's reason in the `note` column. They are still mostly true: the figures below
measure that.

| Level | Issues | What |
|---|---|---|
| `high` | 2 | a § numbered twice |
| `medium`, needs reading | 520 | a cited §, ledd or item is missing: the kind of error that needs fixing |
| `low` | 12,544 | among them 2,546 hjemmel issues and 579 references to a repealed provision |

The counts are after the parser fixes of 12 December (below). On 10 December they were 603 medium and 12,634 low, with
582 references to a repealed provision.

## The split this led to

From code after 0a7025b until Lovdata's answer, the list had three levels instead of two. The figures come from the two checks below.

| Level | Issues | Real in the checks |
|---|---|---|
| `high`: hjemmel, repealed provision, § numbered twice | 504 | about 81% (39 of 48) |
| `medium`, needs reading: a cited §, ledd or item is missing | 603 | about 33% (17 of 52) |
| `low` | 12,129 | not checked |

## Checking the medium issues with a free model

`tools/read/check.py` gives each medium issue to a free OpenRouter model (`meta/muse-ember-1.1:free`) twice, with
two different prompts, and keeps the two verdicts. To test it, it first read the 150 issues Claude checked above
(`--calibrate`). Of those, 49 are medium under today's code:

| Model's two readings | Medium issues | Claude says real |
|---|---|---|
| both real (**confirmed**) | 16 | 15 |
| one real, one not (**split**) | 9 | 6 |
| neither real (**rejected**) | 24 | 3 |

- **Confirmed issues mostly hold up.** But the test set has more real issues (49%) than the medium list as a whole
  (24–33%). On the whole list, expect roughly 8 to 9 of 10 confirmed issues to be real.
- **The rule misses real issues.** Requiring both readings lets about a third of the real ones go (9 of 24). Split
  issues are about as likely real as not, so they stay listed as split, not dropped.
- On all 150 issues, the first reading agrees with Claude 128 times; the second, 118.

### All 603 medium issues, 9 December 2026

**AI-checked, by the free model only.** Each issue's two readings and reasons are in
[medium-checked.csv](medium-checked.csv). The `result` column says confirmed, split or rejected.

| Result | Issues | Missing § | Missing ledd, number or letter |
|---|---|---|---|
| confirmed (both readings say real) | 198 | 28 | 170 |
| split (one reading says real) | 64 | 15 | 49 |
| rejected (neither says real) | 341 | 143 | 198 |

- Going by the test above, most confirmed issues are real, about half the split ones are, and a few rejected ones are.
- 7 of the 36 issues sent to Lovdata on 8 December are medium. The model confirmed all 7.
- The run cost $0 and used 1.9 million tokens in and 1.5 million out.

### After the parser fixes, 12 December 2026

The rejected readings were grouped by cause, and four kinds of misreading were fixed in `tools/refs_no.py`: an old act
cited by its short name in an older act (such as straffeloven in a 1961 forskrift), an act named by its full title, flat
ranges such as "§ 1-3" in acts numbered 1, 2, 3, and chapter letters such as "§ 13 a-4". Each kind has labelled rows
in `tests/refs/candidates.csv` (C248–C259, AI-checked).

| Result | Before | After |
|---|---|---|
| confirmed | 198 | 194 |
| split | 64 | 55 |
| rejected | 341 | 266 |
| not read yet (new) | 0 | 5 |
| medium in all | 603 | 520 |

- Confirmed among medium rises from 33% to 37%.
- 4 confirmed issues are gone. 2 cite bilforskriften § 5d, now read as the earlier bilforskrift; 2 cite
  kjøretøyforskriften § 23-3 nr. 21–30, now read in the right act.
- 1 new medium issue is a misreading the fixes caused: "§ 11" of "skolens reglement" in forskrift/2017-06-27-1229
  § 1-10 is read as § 11 of lov/2024-03-08-9. It is not fixed yet.

## By type, last two checks together (100 issues)

| Issue | Real | Range (95%) |
|---|---|---|
| Legal basis (hjemmel) is a repealed provision | 18 of 20 | 70–97% |
| Legal basis (hjemmel) is a § that does not exist | 4 of 5 | 38–96% |
| Refers to a repealed provision | 17 of 23 | 54–87% |
| **Hjemmel and repealed, together** | **39 of 48 (81%)** | **68–90%** |
| Refers to a § that does not exist | 7 of 17 | 22–64% |
| Refers to a ledd, number or letter that does not exist | 10 of 35 | 16–45% |
| **Missing §, ledd or item, together** | **17 of 52 (33%)** | **22–46%** |

- **Hjemmel and repealed issues are mostly real.** Most of the false ones name an old provision on purpose: a
  transitional chapter, or a rule for a past round or year.
- **Missing-target issues are mostly the tool's mistake.** There are three causes:
  - The parser read the words wrong. Examples: "å" read as a letter, "§ 6-10" meaning §§ 6 to 10, "§ 6-11 a" with
    the "a" dropped, an old act meant by an old text.
  - The structure does not hold paragraphs inside a list item, rows of a table, or §§ numbered with a letter.
  - Lovdata's own links have typos ("bokstrav-b").

## Earlier checks

| Code | Real | Range (95%) | What changed after it |
|---|---|---|---|
| 9371aec | 36% (18/50) | 24–50% | repeal and transition text, annexes, "nr." as a numbered ledd, ledd numbering go low |
| 774e862 | 42% (21/50) | 29–56% | numbered ledd "12.", lists split by a paragraph, own-§ and transition-act downgrades |
| 91ffa16 | 60% (30/50) | 46–72% | lane B: own § vs the law's §, "forskrift til X-loven", full titles |
| f7c9ec9 | 52% (26/50) | 39–65% | (latest) |
