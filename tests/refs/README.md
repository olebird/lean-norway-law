# Labelled references (lane B's done check)

`candidates.csv` holds 211 reference strings from the corpus. Lane B passes when `tools/refs_no.py` gets at least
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
