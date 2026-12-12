# Labelling guide: issues in a paragraf (§)

**AI-checked.** This set is labelled by Claude: two labellers work blind and alone, then an adjudicator settles the
differences. No human labels or spot-checks it.

You get 100 paragrafs (§) of Norwegian law in force, in `data/eval/items.md` (the same content as `items.jsonl`). Each
item gives the act, the § and, when the act has them, its definition paragrafs. Read the § as it stands on
**2026-12-08** and list the issues in it.

**What to read.** Read only `data/eval/items.md` (or `items.jsonl`) and this guide. Don't open anything else in the
repo, and in particular not `prompts/`, `out/`, `tools/read/` or another labeller's file.

## What counts as an issue

Only these kinds count. Label an issue only if a careful Norwegian lawyer would agree it is a fault in the text as it
stands today. When in doubt, leave it out or mark it `"confident": false`.

| Kind | Family | It is an issue when… | It is not an issue when… |
|---|---|---|---|
| `draftingError` | wording | the words are plainly wrong: a missing or doubled word, a wrong word or ending that changes or blurs the meaning, a sentence that doesn't parse, a typo in a number or name | old spelling or old language (an act from 1751 is written as in 1751), style you would write differently, nynorsk |
| `contradiction` | logic | two statements in the § (or the § and a definition shown) can't both be followed | one is a general rule and the other an exception to it |
| `circularDefinition` | logic | a term is defined by itself, or two terms by each other, so neither gets a meaning | |
| `undefinedTerm` | logic | the § uses a term as if it had a set meaning ("godkjent virksomhet", "registeret") and neither it nor the definitions shown give one, and ordinary language doesn't settle it | the term has an ordinary meaning that fits |
| `impossibleCondition` | logic | a condition can't be met (it requires something that can't happen, or a date that can't come) | it is merely hard to meet |
| `numbersDisagree` | logic | numbers in the § don't fit each other: "tre medlemmer" then four named, shares that add up to more than 100 %, a sum that is wrong | |
| `termTwoMeanings` | logic | one term is used in two different meanings in the § and the definitions shown | |
| `deadlinePassed` | outdated | the § sets a date or deadline that has passed, yet still reads as a rule for the future ("innen 1. juli 2015 skal …"), so it is spent or needs updating | the date is when the act came into force, or a transitional rule that on purpose refers to the past ("saker reist før 1. januar 2024") |
| `defunctBody` | outdated | the § names a public body, ministry or office that no longer exists under that name (see the facts below) | the name is still right, or the § speaks of the past on purpose |
| `oldCountyName` | outdated | the § names a county that no longer exists (see below) | the name is a place, not the county, or the § speaks of the past on purpose |
| `wrongReference` | reference | a reference points to a provision that exists, but you can see from the text shown that it is the wrong one (it says "fristen i § 5" and § 5, shown in the definitions, has no deadline) | you can't see the cited provision |

**Not in scope** (checked elsewhere, by machine): a reference to a § that doesn't exist or is repealed, numbering faults
(a skipped or doubled number), and anything about the policy or merits of the rule.

## Facts as of 2026-12-08

- **Counties.** Since 2024 the counties are Østfold, Akershus, Oslo, Innlandet, Buskerud, Vestfold, Telemark, Agder,
  Rogaland, Vestland, Møre og Romsdal, Trøndelag, Nordland, Troms and Finnmark. Gone: Hedmark and Oppland (Innlandet,
  2020), Aust-Agder and Vest-Agder (Agder, 2020), Hordaland and Sogn og Fjordane (Vestland, 2020), Sør- and
  Nord-Trøndelag (Trøndelag, 2018), and the 2020–2023 counties Viken, Vestfold og Telemark, and Troms og Finnmark. Note
  that Østfold, Akershus, Buskerud, Vestfold, Telemark, Troms and Finnmark are valid again since 1 January 2024.
- **Fylkesmannen** is **Statsforvalteren** since 1 January 2021.
- **Ministries, renamed.** Justis- og politidepartementet → Justis- og beredskapsdepartementet (2012). Fiskeri- og
  kystdepartementet and Nærings- og handelsdepartementet → Nærings- og fiskeridepartementet (2014). Miljøverndepartementet
  → Klima- og miljødepartementet (2014). Arbeids- og sosialdepartementet → Arbeids- og inkluderingsdepartementet (2022).
  Barne-, likestillings- og inkluderingsdepartementet → Barne- og familiedepartementet (2019). Kommunal- og
  moderniseringsdepartementet → Kommunal- og distriktsdepartementet (2022); its IT and state-administration tasks →
  Digitaliserings- og forvaltningsdepartementet (2024). Olje- og energidepartementet → Energidepartementet (2024).
  Fornyings-, administrasjons- og kirkedepartementet: gone (2014). Sosial- og helsedepartementet: gone (2002).
- **Agencies, renamed or gone.** Sosial- og helsedirektoratet → Helsedirektoratet (2008). Statens forurensningstilsyn
  → Klima- og forurensningsdirektoratet (2010) → Miljødirektoratet (2013); Direktoratet for naturforvaltning →
  Miljødirektoratet (2013). Rikstrygdeverket, trygdekontorene and Aetat → NAV (2006). Kredittilsynet → Finanstilsynet
  (2009). Post- og teletilsynet → Nasjonal kommunikasjonsmyndighet (2019).

## What to write

One JSON object per item, one per line, all 100 items in order, to the file you are given:

```json
{"id": "E001", "issues": []}
{"id": "E002", "issues": [{"kind": "oldCountyName", "path": "ledd-2", "quote": "Sør-Trøndelag", "note": "Sør-Trøndelag fylke ble en del av Trøndelag i 2018.", "confident": true}]}
```

- `path`: the line tag the words stand under (`ledd-2`, `ledd-1/bokstav-a`), or `""` for the heading.
- `quote`: the exact words the issue rests on, copied from the § (not from the definitions), as short as makes the point.
- `note`: one sentence saying what is wrong.
- One issue per fault. The same outdated name three times in one § is one issue.
