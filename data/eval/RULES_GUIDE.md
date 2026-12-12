# Labelling guide: the rules (norms) in a paragraf (§)

**AI-checked.** This set is labelled by Claude: two labellers work blind and alone, then an adjudicator settles the
differences. No human labels or spot-checks it.

You get some of the 100 paragrafs (§) of Norwegian law in `data/eval/items.md`. Each item gives the act, the § and,
when the act has them, its definition paragrafs. Write down every norm in the § itself, as it stands on 2026-12-12.

**What to read.** Read only the item file you are given and this guide. Don't open anything else in the repo, and in
particular not `prompts/`, `out/`, `tools/read/` or another labeller's file.

## The kinds

Each norm has one kind (`norm`):

| `norm` | When |
|---|---|
| `plikt` | someone shall or must do something |
| `forbud` | someone shall not, must not or may not do something |
| `adgang` | someone may do something: a permission or a free choice |
| `kompetanse` | a body or person can make a decision, give a forskrift, grant a permit or otherwise change someone else's legal position |
| `rettighet` | someone has a right to or a claim on something |
| `unntak` | a rule does not apply, or not fully, in some cases |
| `definisjon` | what a term means, or whom and what the act covers (virkeområde) |
| `straff` | punishment, fine, overtredelsesgebyr, tvangsmulkt or another sanction |
| `virkning` | a legal effect that happens by itself: entry into force, something lapsing, being void, being deemed given |

## The fields

- `path`: where the norm is stated, as the line is marked (`"ledd-2"`, `"ledd-1/bokstav-a"`), or `""` for the heading.
  A norm that spans a list goes on the line that opens the list (`"ledd-1"`).
- `norm`: the kind.
- `who`: whom the norm binds or empowers, short ("arbeidsgiver", "departementet"). `""` if no one is named or implied.
- `what`: what the norm says, short and in your own words.
- `conditions`: the conditions for the norm to apply, each short. `[]` if none.
- `exceptions`: exceptions to this norm stated in the same ledd, each short. `[]` if none.
- `quote`: the core words the norm rests on, copied character for character from the § (never from the definitions
  shown with it), at most 25 words.

## How to split the text into norms

The kinds above come from the instructions the model was given. Where those leave a choice open, follow these
conventions, so that the two labellers and the model are measured against the same thing:

1. **One norm per legal consequence for one addressee.** Two sentences with two different duties are two norms. One
   sentence that both obliges and empowers ("skal søke og kan klage") is two norms. The same duty said twice is one.
2. **Lists.** A list of conditions or cases (bokstav a, b, c) leading to one consequence is one norm, with the list
   items as `conditions`. A list of what a duty covers ("søknaden skal inneholde a, b, c") is one norm.
   **Exception:** a list of defined terms gives one `definisjon` norm per term.
3. **Exceptions.** An exception to a norm in the same ledd ("med mindre", "unntatt", "dette gjelder ikke når")
   goes in that norm's `exceptions`. A sentence, ledd or § that switches off a rule stated elsewhere (another ledd,
   another §, another act: "Første ledd gjelder ikke for …", "Kravet i § 5 gjelder ikke når …") is its own
   `unntak` norm.
4. **Power to waive.** "kan gjøre unntak", "kan dispensere", "kan i særlige tilfeller tillate" is `kompetanse`.
5. **adgang or kompetanse.** `kompetanse` when someone can make a decision that binds or changes the position of
   others: vedtak, forskrift, tillatelse, pålegg, dispensasjon, appointing or approving. `adgang` when someone may
   act or choose (a party may bring a companion, an applicant may withdraw, an office may hold a meeting by video).
6. **Sanctions** phrased as a power ("kan ilegge overtredelsesgebyr") are `straff`, not `kompetanse`.
7. **plikt.** "skal", "må", and prescriptive present tense ("Disputasen ledes av dekan", "Søknaden sendes til …")
   are `plikt`, unless the sentence gives a power to decide or appoint (then `kompetanse`). "bør" is `plikt`; keep
   "bør" in `what`.
8. **rettighet.** "har rett til", "har krav på", "kan kreve" (a claim against someone). Don't add the matching duty
   unless the text states it too.
9. **Virkeområde.** In a § on virkeområde, "gjelder for …" and "gjelder ikke for …" are both `definisjon`.
10. **No norms:** formål §, headings, repealed text, bare references ("Se § 5"), text that only informs.

When you are unsure of the kind, pick the closest and move on; the adjudicator settles it.

## What to write

One JSON line per item, in the item order, to the file you are told:

```json
{"id": "E001", "rules": [{"path": "ledd-1", "norm": "plikt", "who": "fakultetet", "what": "holde disputas innen seks
måneder etter at avhandlingen ble funnet verdig", "conditions": [], "exceptions": [], "quote": "Offentlig forsvar av
avhandlingen, disputas, skal normalt avholdes innen seks måneder"}]}
```

(one line per item in the file; the example is wrapped here for reading). An item with no norms gets `"rules": []`.
