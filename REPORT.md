# Report

## Corpus (Phase 0 measurement, 2026-12-08)

Source: Lovdata's open data (NLOD 2.0), `gjeldende-lover` and `gjeldende-sentrale-forskrifter`, fetched 2026-12-08.
Reproduce with `tools/fetch_corpus.sh && python3 tools/measure_corpus.py`.

| What | Count |
|---|---:|
| Documents | 5,933 |
| Laws (lover) | 753 |
| Central regulations (forskrifter) | 3,477 |
| Delegations (delegeringer) | 1,434 |
| Instructions (instrukser) | 186 |
| Decisions of the Storting (stortingsvedtak) | 83 |
| Paragrafs (`legalArticle`) | 95,788 |
| Paragrafs repealed but still present | 2,483 |
| Paragrafs not yet in force (`futureLegalArticle`) | 404 |
| Ledd (approximate, regex count) | 183,307 |
| List items (nr., bokstav) | 186,018 |
| Links to laws in the text | 116,511 |
| Links to regulations in the text | 127,059 |
| Links to EU acts in the text | 42,942 |
| Documents with a `Hjemmel:` header | 5,112 |
| Hjemmel targets | 22,066 |
| Characters of text (excluding amendment notes) | 97.4 million |
| Tokens, rough (characters / 4) | about 24 million |
| Language | 1,586 `nb`, 133 `nn`, 4,213 `no` (unspecified) |

## What the markup already gives us

- **Hjemmel is structured.** Each regulation lists its legal basis as links (`lov/2007-02-16-9/§11`). The invalid-hjemmel
  check is a join against the structure; no text parsing is needed.
- **Lovdata has linked 243k references.** How many are left unlinked is not yet known. For a reference that is linked, the act and paragraf are given. Some links
  go down to ledd (`…/ledd/2`, at least 5,800 of them) or sentence (`…/setning/1`).
- **Repealed paragrafs** usually stay as a heading, "(Opphevet)". Some acts drop them entirely (valutalova). See
  SCHEMA.md 3.
- **Not-yet-in-force text** is marked (`futureLegalArticle`, `dateInForce` = "Kongen bestemmer").
- **Old and new acts share short titles.** `forvaltningsloven` names both the 1967 act and the 2025 act, and
  `barnelova` names both the 1981 and the 2025 act. 20 names are shared by two laws, 188 by any two documents.
