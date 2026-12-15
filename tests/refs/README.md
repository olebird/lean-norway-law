# Labelled references (lane B's done check)

`candidates.csv` holds 247 reference strings from the corpus (211 drawn, 34 added from I1's checks, 2 for a parser fix; see the end). Lane B passes when `tools/refs_no.py` gets at least
95 % of them exactly right: `python3 tests/refs/check.py`.

`make_candidates.py` drew them with fixed quotas per `bucket` (see the script). **Never rerun it over the labelled
file.**

## How to label (about 2 hours)

For each row, read `before` ⟦`raw`⟧ `after` and fill in `expected`. Leave `note` for anything odd. Don't change other
columns.

- `raw` is the marked words. Label the reference those words belong to.
  - **Link rows** (`source` = `link`): one reference is the link plus the words right after it that narrow it
    ("fjerde ledd bokstav a", "første og annet ledd"). The `href` column gives the act and §.
  - **Text rows**: the whole reference the marked words start or sit in, including a list ("§§ 3 og 4"), a range, and
    an act named after it ("§ 3 i lov 17. desember 1976 nr. 100").
  - **Hjemmel rows**: the `raw` href itself. `after` shows the header text.
- `para` and `unit` say which § and chapter the row sits in. Use them for "første ledd", "denne paragraf" and "dette
  kapittelet".

## What to write in `expected`

One target is `ACT [§ or unit] [path] [punktum-N]`, separated by spaces. Several targets are separated by `;`.

| Part | Write | Examples |
|---|---|---|
| ACT | the Lovdata id, or `.` for this document, or `name:<word>` for an act named by its short title, or `?` when the text doesn't say which act | `lov/1967-02-10`, `.`, `name:forvaltningsloven`, `?` |
| § | as in the `para` column: no spaces, letter attached | `§14`, `§3-2a`, `§21-4a` |
| unit | a chapter | `kap5`, `kapII` |
| path | `ledd-N`, `nr-N`, `bokstav-x`, joined by `/` | `ledd-2/bokstav-a`, `ledd-1/nr-3` |
| relative ledd | `rel:` and the words | `rel:forrige-ledd`, `rel:siste-ledd`, `rel:dette-ledd` |
| punktum | `punktum-N` or `punktum-siste` | `punktum-1` |
| range ("til", "–") | `first..last`, not expanded | `§3-1..§3-5`, `ledd-1..ledd-3` |
| not a reference | `none` | |

"og" and "eller" make separate targets. "til" and "–" make one range.

Three rules for edge cases:
- **A new `§` starts a new reference.** In "§ 3-24, ⟦§ 4-6⟧ og § 4-16" the row is just `. §4-6`. Numbers without their
  own `§` ("§§ 3, 4 og 6", "§ 14 og 15") belong to one reference. An act named before the first `§` carries on:
  in "folketrygdloven § 8-2 og ⟦§ 8-3⟧" the row is the folketrygdloven's `§8-3`.
- **A punktum with no ledd named means this ledd.** "Første punktum" alone in `para` §24 is
  `. §24 rel:dette-ledd punktum-1`.
- **A range whose two ends are both links** ("§§ 16-20 til 16-29", both numbers linked): the first link's row is the
  range `§16-20..§16-29`; the second link's row is just `§16-29`.

## Worked examples

| Row | `expected` |
|---|---|
| link `§ 4-6` (href `lov/2005-06-17-62/§4-6`), after "fjerde ledd bokstav a. Det …" | `lov/2005-06-17-62 §4-6 ledd-4/bokstav-a` |
| link `§ 8` (href `lov/2010-01-01-1/§8`), after "første og andre ledd." | `lov/2010-01-01-1 §8 ledd-1; lov/2010-01-01-1 §8 ledd-2` |
| text "første til tredje ledd" in `para` §6 | `. §6 ledd-1..ledd-3` |
| text "§ 26 i lov 4. februar 1960 nr. 2 om borettslag" | `lov/1960-02-04-2 §26` |
| text "forvaltningsloven" | `name:forvaltningsloven` |
| text "kapittel 5" in this act | `. kap5` |
| text "denne lova" | `.` |
| text "siste punktum" after "§ 6 andre ledd" | `. §6 ledd-2 punktum-siste` |
| text "i medhald av lov" (no particular act) | `none` |

Time: about 30 seconds a row, so about 2 hours for 211 rows.

## The labels in `candidates.csv` (AI-checked, 2026-12-08)

Claude wrote the labels; no human has reviewed them. Two labellers, Claude Opus and Claude Sonnet, each labelled all 211 rows blind: they did not see `refs_no.py` or `check.py`. 162 rows got the same confident label from both. A third, blind pass read the law text and settled the other 49 rows, using the conventions below. Where it departs from both labellers, or applies convention 1, 2 or 5, the reason is in `note`. Three rows are `skip` (convention 10): their `expected` is blank, so `check.py` leaves them out, and 208 rows are scored.

These conventions take precedence over the rules above where the two differ:

1. **Label what the words mean.** If the href and the words disagree (the link says §15 but the words say "denne lova", or the link covers "§ 4" of "§ 4a"), the words win.
2. **Context beyond the ledd counts.** An act named in a list intro ("følgende bestemmelser i forsikringsvirksomhetsloven: § 3-24, ⟦§ 4-6⟧ …") or just before carries on to the row. The `. §4-6` example above is wrong when such an intro exists.
3. **Narrowing words before a link** ("første og tredje ledd i § 6") belong to the row, like words after it.
4. **A number with no § and no link of its own after a linked one** ("§ 4 og 9", "kapittel 8 og 9") is a second target on the same row. A later number with its own link is its own row.
5. **Act ids.** Write the Lovdata id when the act is clear: from the date and number, the context, or a title that fits exactly one act. An act cited by date alone takes the one catalogue document of that date. If none has that date, use the date-only id and note "not in corpus". If several do, write `?`. Use `name:<title>` (spaces as `_`) only when the title fits more than one act and the context does not decide, or fits none (C114). When a date and a short title disagree, the date wins.
6. **"siste ledd"** is `rel:siste-ledd`, with the § when one is named. "nest siste punktum" is `punktum-nest-siste`.
7. **A letter after a § number** ("§ 3b"): if the structure has `§3b`, it is the §; otherwise it is `bokstav-b`.
8. **Roman sub-items** "(i)", "(ii)" are `romertall-i`, `romertall-ii`. "(3)" and "stykket" are ledd.
9. **A range inside a path** is `ledd-1/bokstav-a..bokstav-c`.
10. **Out of scope:** a chapter inside an annex ("kapittel 37 i vedlegg I") is `skip`. A budget chapter, a heading, or a general "i lov" naming no act is `none`.

## Rows added from I1's blind check (AI-checked, 2026-12-08)

C212–C220 (bucket `I1`) are 9 parser misreads that an AI blind check of the resolver's issue list found;
C221–C233 are 13 more from a second check, and C234–C245 12 from a third. Their `expected` is I1's reading, written
out in full where I1 abbreviated (C235: I1 wrote "own §20 ledd-2" for "§ 20 annet ledd nr. 1 til 5"). 244 rows are
scored in all.

Known misses, where the words alone don't decide:
- C219: "kapittel 3–19" reads as a range; the resolver can settle it from the target's sub-chapters.
- C222: "§ 86 og § 87 første eller tredje ledd": the hrefs put the ledd on § 86, and both §§ exist.
- C088 (drawn row): "tidligere § 4a" needs a § of the previous forskrift.

C220 passes since the parser reads the target act's § list (convention 7 for any act in the corpus). C215 passes
since it also reads each §'s ledd and list items: verdipapirfondloven § 5-1 has no fourth ledd, this act's does.

Disputed (C230, C231): I1 labelled "§ 10-42-3 a" and "§ 79 bokstav a" as `ledd-1/bokstav-a`. The words name no
ledd, and the parser gives `bokstav-a` alone (convention 7), so both count as misses. The resolver should accept a
bokstav that the target holds in its first ledd.

## Rows added for the letter-suffix fix

C246–C247 (bucket `L-plain`): "§ 2-1a" and "§ 14a" where the act has no such § and the § before the letter has no
list. The parser keeps the § as written, so the resolver reports a missing §, not a missing bokstav under § 2-1 or § 14.

## Rows added for four parser fixes (AI-checked, 2026-12-12)

A free model read the 603 medium issues twice and rejected 341. Claude grouped the rejections by cause; C248–C259
(bucket `I1`) cover the four biggest groups the parser can fix by rule, three rows each:

- **A full title with no date** (C248–C250): "lov om norsk internasjonalt skipsregister § 12", where the title in
  `titles.jsonl` ends in a short name ("[NIS-loven]"), and "forskrift om plantehelse § 4", a listed name. C249:
  "samme lov" after such a title.
- **A chapter letter after a space** (C251–C253): "§ 13 a-4", "§ 28 A-1", "§ 16 A-2" are §§ of chapters 13 a, 28 A,
  16 A, not § 13 bokstav a or § 28.
- **An old act under its old name** (C254–C256): a 1961 regulation's "straffelovens § 39 nr. 5" is the act of 1902,
  which is not in the corpus. When a text older than the act a name now means cites a § or item that act lacks, and
  its § has no amendment note since that act, the parser leaves the act open (`?`). C256 is the guard: its § was
  amended after the act, so the name means the act in force.
- **An old-style range** (C257–C259): "§ 1-3", "§§ 29-33", "23-32 a" in an act numbered 1, 2, 3 that has both ends
  and no such §: §§ 1 to 3.

Left alone: targets that exist under another name or nesting (resolver and
structure), a law named earlier in the § that "lovens § 3-14" means, and words that name no act (EU articles).
