"""Write data/titles.jsonl: every name a document is cited by (short title, abbreviation) mapped to its Lovdata ID.

Names come from Lovdata's own header ("Korttittel: Arbeidsmiljøloven – aml") and the parenthesis at the end of the
title ("... (arbeidsmiljøloven)"). A name shared by two documents is kept on both rows with "ambiguous": true, so a
resolver must not pick one silently. Usage: python3 tools/build_titles.py [corpus] > data/titles.jsonl
"""
import collections, glob, html, json, re, sys

KIND = {"nl": "lov", "sf": "forskrift", "del": "delegering", "ins": "instruks", "stv": "stortingsvedtak"}


def dd(s, cls):
    m = re.search(rf'<dd class="{cls}">(.*?)</dd>', s, re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""


rows = []
for f in sorted(glob.glob(f"{sys.argv[1] if len(sys.argv) > 1 else 'corpus'}/gjeldende-*/*/*.xml")):
    s = open(f, encoding="utf-8").read()
    title, short = dd(s, "title"), dd(s, "titleShort")
    names = [n.strip() for n in re.split(r"\s+[–-]\s+", short) if n.strip()]
    m = re.search(r"\(([^()]+)\)\s*$", title)
    if m and len(m.group(1).split()) <= 3:  # "(arbeidsmiljøloven)", not "(med endringer ...)"
        names.append(m.group(1))
    names = sorted({n.lower().rstrip(".") for n in names})
    rows.append({"id": dd(s, "refid"), "kind": KIND[f.split("/")[-2]], "title": title, "names": names})

owners = collections.defaultdict(set)
for r in rows:
    for n in r["names"]:
        owners[n].add(r["id"])
for r in rows:
    r["ambiguous"] = sorted(n for n in r["names"] if len(owners[n]) > 1)
    print(json.dumps(r, ensure_ascii=False))
print(f"{len(rows)} documents, {len(owners)} names, {sum(len(v) > 1 for v in owners.values())} ambiguous", file=sys.stderr)
