# Schema: the contract between the lanes

Every lane reads and writes these files. Change this file only through the integration owner (see PLAN.md); a lane
that needs a change asks for it and does not edit it.

All files are JSON Lines, UTF-8, one object per line. `null` means "does not apply", never "unknown".

**Text normalisation:** every `text`, `tail` and `title` has its HTML entities decoded, every run of whitespace
(including NBSP and newlines) collapsed to one space, and leading and trailing space removed.

## 1. Identifiers

| Thing | Form | Example | Source in Lovdata's markup |
|---|---|---|---|
| Act (document) | Lovdata refid | `lov/2005-06-17-62`, `forskrift/2014-07-01-1019` | `<dd class="refid">`; link `href` before the first `/§` |
| Unit (chapter, part, annex) | Lovdata `data-name` of the `section` | `kap2`, `kapIII`, `kap1.2`, `del1`, `delA`, `vedlegg1`, `regel3` | `<section class="section" data-name=…>` |
| Paragraf | Lovdata `data-name` of the `legalArticle`, as written | `§3`, `§3-2`, `§3a`, `§3-2a`, `§5A-1`, `§1-2-1`, `a5` (Artikkel 5), `gdpr/a5` (embedded instrument) | `<article class="legalArticle" data-name=…>` |
| Path inside a paragraf | segments joined by `/`, empty for the paragraf itself | `ledd-2`, `ledd-1/bokstav-a`, `ledd-3/nr-2/bokstav-b`, `ledd-2/avsnitt-1` | see 2 |

Grunnloven is the one refid shared by two documents: the bokmål text (`nl-18140517-000.xml`) is `lov/1814-05-17`, the
nynorsk text (`nl-18140517-000-nn.xml`) is `lov/1814-05-17-nn`. Links to `lov/1814-05-17` mean the bokmål text.

A full location is `(act, para, path)`. Written out: `lov/1988-05-06-22 §4 ledd-2/avsnitt-2`.

## 2. Path segments

| Segment | Meaning | Markup | Cited as |
|---|---|---|---|
| `ledd-N` | the N-th ledd of the paragraf, counted by position (1-based) | a `legalP` or `numberedLegalP` that is a direct child of the `legalArticle` | "annet ledd", "(2)" |
| `avsnitt-N` | the N-th paragraph inside a numbered ledd that has a heading, e.g. permitteringslønnsloven § 1 (2) | `legalP` inside a `numberedLegalP` | not cited in v1: "(2) første punktum" is read as `ledd-2`, punktum 1 |
| `nr-L` | list item with an arabic label | `<ol type="1">`, `<li data-name="3.">` | "nr. 3" |
| `bokstav-L` | list item with a letter label | `<ol type="a">` | "bokstav c" |
| `romertall-L` | list item with a roman label (`i`, `ii`, `IV`) | `<ol type="i">` or `type="I"` | "(ii)", "IV" |
| `punkt-L` | list item of any other kind; a `marginIdArticle` label keeps its dots (`punkt-1.2.1`) | `<ol>` with no known `type`, `marginIdArticle` | "punkt 2" |
| `punkt-N` | bullet list item, counted by position (1-based); `label` is `"1"`, `"2"`, … | `<ul>`, `<li data-name="-">` (Lovdata's own ids say `…-punkt-N`) | "første strekpunkt" |

Rules:
- **A `numberedLegalP` is a ledd.** Its `label` is `data-numerator`. If the numerator is not equal to the position,
  that is a numbering fault candidate. Don't renumber it.
- **A `leddfortsettelse` (`<p class="leddfortsettelse">`) is not a new ledd.** It is the ledd's words after its list, kept in `tail`.
- **A list directly under the paragraf (no ledd around it) starts the path**: `nr-1`, `bokstav-a/nr-2`.
- **`<ol type>` tells a letter `i` from a roman `i`.** Don't guess from the label.
- **A ledd whose whole text is `– – –` is elided by Lovdata.** It keeps its position and has status `elided`.
- **Punktum (sentence) is not a path segment.** Lovdata's links sometimes go to `…/ledd/2/setning/1`, but v1
  resolves those to the ledd and records the punktum number only on the reference (see 5).

## 3. Status

| Value | Meaning | How it is known |
|---|---|---|
| `inForce` | in force | default |
| `repealed` | repealed, still present as a heading | the paragraf's `legalArticleTitle` or the unit's heading ends in a parenthesis starting with `Opphevet` or `Oppheva`: `\((Opphevet\|Oppheva)\b[^()]*\)\.?$` on the normalised text |
| `future` | adopted but not yet in force | `futureLegalArticle`, or the act's `dateInForce` is "Kongen bestemmer" with no date |
| `elided` | text left out by Lovdata | text is `– – –` |

The repeal rule matches `(Opphevet)`, `(Oppheva)`, `(Opphevet ved lov 20. juni 2003 nr. 45).` and `Kapittel 7. (Opphevet)`:
2,598 paragraf titles and 272 unit headings in the corpus. It applies to `paragraf` and `kapittel` rows.

Some acts drop repealed paragrafs completely. Valutalova (`lov/1950-07-14-10`) holds only §§ 4, 7, 8 and 10, and its
`miscInformation` says the rest are repealed. A missing paragraf is therefore "absent", not "never existed", unless the
act's own numbering shows it never existed. Such acts have `drops_repealed: true` in the catalogue (see 4). The
resolver records `absent` for a missing paragraf in them, and the fault reading decides. In every other act a missing
paragraf is `missingPara`.

## 4. `catalogue.jsonl`: one row per document (written by lane A)

```json
{"id": "lov/2005-06-17-62", "kind": "lov", "lang": "nb", "title": "Lov om arbeidsmiljø, …",
 "names": ["aml", "arbeidsmiljøloven"], "status": "inForce", "date_in_force": "2006-01-01",
 "ministry": ["Arbeids- og inkluderingsdepartementet"], "hjemmel": ["lov/2007-02-16-9/§11"],
 "amending": false, "file": "gjeldende-lover/nl/nl-20050617-062.xml"}
```

- `kind`: `lov`, `forskrift`, `delegering`, `instruks` or `stortingsvedtak`, from the folder (`nl`, `sf`, `del`, `ins`, `stv`).
- `lang`: `nb`, `nn` or `no`, from `<html lang>`.
- `status`: the open data holds only current documents, so every act is `inForce` except:
  - `future` when `dateInForce` is "Kongen bestemmer" and gives no date.
  - A missing `dateInForce` (140 documents, valutalova among them) means `inForce` with `date_in_force: null`.
  - A `dateInForce` that is not a date ("Budsjettåret 2026", "Inntektsåret 2021") is kept as written.
- `hjemmel`: the hrefs in `<dd class="basedOn">`, exactly as written.
- `drops_repealed`: `true` for the acts listed in `data/drops_repealed.jsonl`, else `false`. That list is kept by the
  integration owner, and each row quotes the act's `miscInformation` saying its other paragrafs are repealed or left
  out (5 acts in the corpus, valutalova among them). Nothing infers it from references.
- `amending`: `true` when the document only changes other acts. Its `futureLegalArticle` rows stay under the amending
  document in `structure.jsonl` with status `future` (fixture `lov/2010-12-17-84`). Lane A adds `"amends": "<act id>"`
  to those rows when the markup names the target. The resolver uses them to tell `future` from `missingPara`.

## 5. `structure.jsonl`: one row per node (written by lane A)

```json
{"act": "lov/1988-05-06-22", "unit": null, "para": "§4", "path": "ledd-2/avsnitt-2", "kind": "avsnitt",
 "label": "2", "status": "inForce", "title": null, "text": "Utbetalingen etter § 3 tredje ledd skal …", "tail": null}
```

- `kind`: `kapittel`, `paragraf`, `ledd`, `avsnitt`, `nr`, `bokstav`, `romertall` or `punkt`.
  - A `kapittel` row has `para: null` and `path: ""`, and its `label` is the unit's `data-name`.
  - A `paragraf` row has `path: ""` and its `label` is the `data-name`.
  - A `section` whose `data-name` starts with `§` and that holds ledd directly (no `legalArticle`, e.g.
    `forskrift/1999-11-19-1158` §1-1) is a paragraf: it gets a `paragraf` row, not a `kapittel` row.
  - Other rows have the last path segment's label.
- `unit`: the innermost enclosing unit's `data-name`. It is set on `kapittel` and `paragraf` rows, and `null` on rows inside a paragraf.
- `title`: the heading of the paragraf or unit, or a numbered ledd's own heading, e.g. "(Arbeidstaker)" becomes `Arbeidstaker`.
- `text`: the node's own words. It leaves out child nodes, lists, `changesToParent` (amendment notes), footnotes and
  footnote markers. A numbered ledd's text has its `(N)` prefix removed.
- `tail`: the `leddfortsettelse` words, or `null`.
- `xml_id`: the Lovdata element `id` of the node (`kapittel-1-paragraf-2-nummer-1`), or `null` if it has none. This
  is the join key between lanes: lane B records where a reference sits by `xml_id`, and the resolver maps it to
  `para`/`path`. The fixtures don't list it.
- Rows come in document order.

## 6. `refs.jsonl`: one row per reference (lane B finds them, the integration owner resolves them)

```json
{"from": {"act": "lov/2005-06-17-62", "para": "§2-3", "path": "ledd-2/bokstav-g"},
 "raw": "§ 4-6 fjerde ledd", "source": "link", "href": "lov/2005-06-17-62/§4-6",
 "target": {"act": "lov/2005-06-17-62", "para": "§4-6", "path": "ledd-4", "punktum": null},
 "outcome": "ok"}
```

- `target` may also hold these keys, which lane B writes and the resolver reads:
  - `unit`: a chapter or other unit (`kap5`, "kapittel 5"), with `para: null` and `path: ""`.
  - `path: "rel:<words>"` for a relative ledd (`rel:forrige-ledd`, `rel:siste-ledd`, `rel:dette-ledd`). The resolver
    replaces it with the real path, worked out from `from`.
  - `range_end: {"para", "path"}` for "§§ 3-1 til 3-5" or "første til tredje ledd". The resolver writes the range as two
    rows, one per end, each with `"range": "start"` or `"range": "end"`. What lies between the ends is not checked in v1.
  - `act: null` when the words don't say which document. Add `name` (e.g. `"forvaltningsloven"`) when a short title
    fits more than one act.
  - `punktum`: a number, `"siste"` or `null`. The resolver does not check punktum in v1.
- **Rows that share a place.** `(act, para, path)` is not unique in 73 acts, and a unit label can repeat within an act.
  A target that matches several rows takes the best status among them: `ok` if any is in force or `elided`, else
  `future` if any is future, else `repealed`. A unit target is matched the same way, on the `kapittel` rows with that label.
- `from` may hold `{"act", "xml_id"}` in place of `para`/`path`. The resolver fills in `para`/`path` from
  `structure.jsonl`, so lane B never computes paths itself.
- `source` says where the reference was found:
  - `link`: Lovdata linked it. Lovdata linked 116k law and 127k regulation references in the body. The link gives the act and paragraf; lane B reads the "fjerde ledd bokstav a" that follows it.
  - `text`: an unlinked reference that lane B found in the words.
  - `hjemmel`: the document's `basedOn` header.
- `outcome` is filled in by the resolver:

| `outcome` | Meaning |
|---|---|
| `ok` | the target exists and is in force or `elided` (an elided ledd is in force; Lovdata only leaves its words out) |
| `missingAct` | no such document in the corpus |
| `missingPara` | the document exists, the paragraf does not |
| `missingSub` | the paragraf exists, the ledd, nr or bokstav does not |
| `missingUnit` | the document exists, the unit (chapter, part) does not |
| `absent` | as `missingPara`, but the act is known to drop repealed paragrafs (see 3) |
| `repealed` | the target exists with status `repealed` |
| `future` | the target exists with status `future`, or is a live place in an act whose status is `future` |
| `notInCorpus` | the target is a document that is not in the open data, e.g. an act repealed before 2001 or an EU act |
| `ambiguous` | the name fits more than one document (see `data/titles.jsonl` `ambiguous`), or `act` is `null` |
| `unresolved` | the words don't give a place: "forrige ledd" in a first ledd, a target that is not a § (an embedded instrument such as `eøsl` or `gdpr/a4`, a table anchor), or a § that is in the act's XML only inside a `vedlegg` (section 10: not read), a ledd with no § ("første ledd" outside any §) |

`tools/resolve.py` is the resolver. An act id that is not in the catalogue is always `notInCorpus`: the open data
can't tell a mistyped id from an act outside it, so v1 never writes `missingAct`. Before it calls a place missing, it
tries the ways a citation leaves a level out:
- `from.xml_id` with no structure row (a `<p>` inside a list item) steps up to the nearest id that has one.
- "§ 3 bokstav b" may sit in a ledd (`ledd-1/bokstav-b`).
- "første ledd" of a paragraf with no ledd rows is the paragraf itself.
- "nr. 5" may be `punkt-5`, because an `<ol>` with no `type` is a punkt list.
- "§ 5 nr. 2" is the ledd whose words start "2." or "(2)" (else `ledd-2`) when the paragraf has no nr or punkt list
  of its own: it numbers its ledd.
- A ledd or avsnitt below the first level is dropped when nothing matches: paragraphs inside a list item are not
  modelled ("bokstav c annet ledd" is the item, "nr. 1 andre ledd bokstav d" is `nr-1/bokstav-d`), and a list split by
  a paragraph sits under `avsnitt-N` (`ledd-8/bokstav-b` is `ledd-8/avsnitt-2/bokstav-b`).
- Paragraf ids match whatever their case (`§68a` is `§68A`).
- Unit labels match whatever their case, and a roman unit number equals the arabic one (`kapvi` = `kapVI` = `kap6`).
- A § id that names a section of §§ (`§2-1` holding `§2-1-1` …) matches that unit: the target becomes
  `{"unit": "§2-1", "para": null}`.
- "§ 4a" read as § 4 bokstav a is `§4a` when that paragraf exists; "§ 3 d" read as `§3d` is § 3 bokstav d when
  `§3d` does not exist and § 3 has that letter.
- A § missing from the structure is looked up in the act's XML: if it is there, it is in a `vedlegg`, so `unresolved`.

A node under a repealed or future ledd or paragraf takes that status.

## 7. `faults.jsonl` (written by integration, lane D and lane E)

```json
{"id": "F000123", "family": "reference", "kind": "invalidHjemmel", "basis": "proved",
 "act": "forskrift/2014-07-01-1019", "para": null, "path": "", "quote": "Hjemmel: lov 16. februar 2007 nr. 9 § 99",
 "evidence": {"target": {"act": "lov/2007-02-16-9", "para": "§99", "path": "", "punktum": null}, "outcome": "missingPara"},
 "note": null}
```

| `family` | `kind` |
|---|---|
| `reference` | `danglingRef`, `refToRepealed`, `refToFuture`, `wrongReference`, `invalidHjemmel` |
| `numbering` | `duplicateDesignation`, `skippedDesignation`, `numeratorMismatch` |
| `wording` | `draftingError` |
| `logic` | `contradiction`, `circularDefinition`, `undefinedTerm`, `impossibleCondition`, `numbersDisagree`, `termTwoMeanings` |
| `outdated` | `deadlinePassed`, `defunctBody`, `oldCountyName` |

- `confidence` (mechanical faults only) is `high`, `medium` or `low`: how likely the issue is an error that needs
  fixing. It is set from AI checks of how often each kind is real (`results/precision.md`) and from Lovdata's answer
  of 10 December 2026:
  - `high`: a § numbered twice.
  - `medium` ("needs reading"): a reference to a §, ledd or item the structure lacks (`missingPara`, `missingSub`),
    not hjemmel. About a third real: most are a misread citation, or a part the structure does not hold. Lovdata
    confirms the real ones are errors to fix.
  - `low`: every hjemmel issue, since the hjemmel field keeps the hjemmel from when the act was made (Lovdata), and
    every reference to a repealed provision, which Lovdata says does not have to be fixed. Both are mostly true (about
    80% in AI checks). Also low: targets outside the open data, `future`, `absent` and `missingUnit` targets, every
    `skippedDesignation` (an item may be repealed and left out) and every `numeratorMismatch` (an unnumbered
    paragraph or table note in between is also counted as a ledd). Any issue also goes `low` when it is found:
    - in plain text with no act or § named (the parser assumed this act),
    - as a § missing from another act that the citing act has itself (the words may mean its own),
    - in text outside any §,
    - in an act whose title says overgang or ikrafttredelse,
    - in text about repeal, transition or commencement: a § whose title says ikrafttredelse, overgang, oppheving or
      endring, or a node whose words say dagjeldende, oppheves, lød or tidligere. Old §§ are named there on purpose.
- `id` in `results/mechanical.csv` is `M` and a short hash of where the words are and what they say: `act`, `para`,
  `path`, the reference's `source` (`text`, `link` or `hjemmel`; none for numbering), the `quote`, and `n`, which of
  the targets read from those words at that place it is, counted in `refs.jsonl` order before any check (0 for the
  first; "§ 17-3 fjerde og sjette ledd" and a range are two). Not the kind or the target: they are the parser's
  reading, and the same issue keeps its id from run to run and when a parser fix reads it another way. Without
  `source` and `n`, 935 groups of issues would share an id (December 2026).
- Faults are only taken from text in force, in documents that are not amending acts ("§ 7 oppheves" points at a
  repealed § on purpose). The same issue at the same place is listed once.
- `basis` says how the fault is known: `proved` (Lean's kernel checks it), `mechanical` (a fixed check, not proved) or `reading` (an LLM read it and a second reading confirmed it).
  `proved` is every numbering fault, every `missingPara`, `missingSub` and `absent` target, and a `repealed` or
  `future` target that is a § in the structure. A target that is a chapter or vedlegg, or a § the structure lacks,
  is `mechanical`: the structure does not model chapters.
- `quote` is the exact words the fault rests on.
- `evidence` by family:
  - `reference`: `target` (the same shape as in `refs.jsonl`) and its `outcome`.
  - `numbering`: the fault sits on the offending node (`para`, `path`). `duplicateDesignation`: two nodes with that path
    in the paragraf, or two paragrafs with that id when `path` is empty; `evidence` is `{}`. `skippedDesignation`:
    `{"before", "skipped", "after"}`, as paths (or paragraf ids when `path` is empty). `numeratorMismatch`: the node
    is a `ledd-N` whose `label` is not N; `evidence` is `{"label"}`.
  - `outdated`: `{"marker"}`, the outdated words, which the `quote` must contain.

## 8. `rules.jsonl` (written by lane D)

```json
{"act": "lov/1988-05-06-22", "para": "§3", "path": "ledd-1", "norm": "plikt",
 "who": "arbeidsgiver", "what": "betale permitteringslønn i arbeidsgiverperiode I",
 "conditions": ["permittering"], "exceptions": [], "quote": "En arbeidsgiver har plikt til å betale …"}
```

`norm` is one of `plikt`, `forbud`, `adgang`, `kompetanse`, `rettighet`, `unntak`, `definisjon`, `straff` or `virkning`.

The full run of 12 December 2026 is committed as `results/rules.jsonl.gz` (written by `tools/export_rules.py`). The
export moves a rule to the § that holds its quote when that is the only § of the act with it (1,136 rules); every
other rule is as the model wrote it. `quote` is copied exactly from the § for about 98 % of rules.

## 9. `formal.jsonl` and `merges.jsonl` (Plan K: rules in a form Lean reasons about)

One row per rule of `rules.jsonl` with kind `plikt`, `forbud`, `adgang` or `rettighet`, translated by the AI:

```json
{"act": "lov/2008-06-27-71", "para": "§21-7", "path": "ledd-1", "norm": "plikt", "rule": 123456,
 "who": "kommunen", "action": "avgjøre søknad om tillatelse", "how": {"hi": 12, "unit": "uker"},
 "facts": ["søknaden er komplett"], "exc": ["tiltaket krever dispensasjon"],
 "qty": [], "quote": "Søknad om tillatelse … skal avgjøres innen 12 uker."}
```

- `act`, `para`, `path`, `norm`, `quote`: as in the rule (`rule` is its line in `rules.jsonl`, from 0).
- `who`: the one party the rule binds or entitles; `action`: what it must, must not or may do, as a short verb phrase.
- `how`: the number the action is done with, when the rule sets one (a deadline, an amount, a measure): `lo` and `hi`
  (either may be left out for an open end) and `unit`. Weeks become days, metres millimetres (`tools/deontic.py`
  `UNIT`); an action carries its unit in its name, so spans in different units are never compared.
- `facts`: conditions that must hold; `exc`: exceptions, facts that must not hold. Short phrases; vague words ("rimelig
  tid", "vesentlig") stay phrases and are never turned into numbers.
- `qty`: conditions on a number of the situation (`{"q": "alder", "unit": "år", "lo": 18}`).
- `basis` (optional, for tests): acts the rule's act is made under; the catalogue's `hjemmel` gives the rest.

`merges.jsonl` says which phrases mean the same: `{"kind": "who", "from": "kommunestyret", "to": "kommunen"}`, with
`kind` one of `who`, `action`, `fact`, `qty`. Phrases are compared in lower case with spaces squashed.

`tools/gen_lean.py --formal formal.jsonl --merges merges.jsonl` numbers parties, actions, facts and quantities and
writes the D layer (`NoLaw/Kernel/Deontic.lean` says what it proves); `--findings` writes what it found:

```json
{"kind": "clash", "a": {"id": 4, "act": "...", "para": "...", "path": "...", "norm": "plikt", "who": "...",
 "action": "...", "quote": "..."}, "b": {...}, "winner": "a", "why": "superior", "beyond_basis": true}
```

`same_para` says both rules are in one §, where a finding is almost always a rule and its exception read without it.
`kind` is `clash` (no conduct obeys both, in a situation where both apply), `permits` (`a` allows what `b` forbids) or
`twice`; `why` is `superior`, `cited` (the other rule's node refers to this rule's §, `--refs`), `special` or `later`, or null
when neither rule prevails.

## 10. Out of scope in v1

- **Content of `vedlegg` units.** Annexes often hold EU acts or conventions as consolidated text, with
  placeholder markers such as `► M7 ◄`. Lane A records the unit rows; checks and reading skip them.
- **Embedded instruments** in a law: paragraf `data-name` with a prefix, e.g. `gdpr/a5` or `eøsl/a1`. They are recorded and not checked.
- **`marginIdArticle` points**, e.g. "1.2.1." in technical regulations. They are recorded as `punkt` rows and not checked.
