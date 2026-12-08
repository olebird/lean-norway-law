"""Draw the reference strings a human labels for lane B's done check. Run once; never rerun over a labelled file.

Usage: python3 tests/refs/make_candidates.py CORPUS OUT.csv
Buckets have fixed quotas so rare forms (nynorsk, ranges, unlinked) are not drowned by bare "§ N" links.
"""
import csv
import glob
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
import refs_no as R  # noqa: E402

ORD = r"(?:første|fyrste|annet|andre|tredje|fjerde|femte|sjette|sjuende|syvende|åttende|niende|tiende|ellevte|tolvte)"
LEDDW = r"(?:ledd|leddet|leden|ledet|punktum|punktumet)"
MONTHS = r"(?:januar|februar|mars|april|mai|juni|juli|august|september|oktober|november|desember)"
TEXT = {
    "T-ledd": rf"\b{ORD}(?: (?:og|eller|til) {ORD})? {LEDDW}\b",
    "T-rel": rf"\b(?:forrige|foregående|føregåande|neste|siste|dette|same|samme) (?:ledd|leddet|leden|punktum)\b|\bdenne paragraf(?:en)?\b|\bdette kapit(?:tel|telet|let)\b",
    "T-this": r"\b(?:denne|dette) (?:lov|loven|lova|forskrift|forskriften|forskrifta)\b|\b(?:loven|lova|forskriften|forskrifta) her\b",
    "T-para": r"§§? ?\d+(?:-\d+)*(?:[A-Za-z]\b| [a-hj-zA-HJ-Z]\b)?",
    "T-kap": r"\b(?:kapittel|kapitlene|kapitla|kap\.) ?[\dIVXL]+[A-Za-z]?\b",
    "T-title": r"\b[a-zæøå][a-zæøå-]{3,}(?:loven|lova)\b",
    "T-date": rf"\b(?:lov|lova|forskrift|forskrifta|forskriften) (?:av )?\d{{1,2}}\. ?{MONTHS} \d{{4}}(?: nr\. ?\d+)?",
    "T-neg": r"\b(?:ved|i medhold av|etter|i) lov\b(?! \d)",
}
QUOTA = {
    "L-tail-ledd": 30, "L-tail-list": 10, "L-tail-sub": 10, "L-href-sub": 12, "L-unit": 6, "L-act": 10,
    "L-split": 8, "L-attached": 3, "L-lead": 4, "L-plain": 10,
    "T-para": 20, "T-ledd": 22, "T-rel": 10, "T-this": 12, "T-kap": 8, "T-title": 14, "T-date": 8, "T-neg": 6,
    "H": 8,
}
CAP_PER_ACT = 3
POOL = 60


def link_bucket(href, text, before, after):
    if re.search(r"/(ledd|setning|bokstav|nummer)/", href):
        return "L-href-sub"
    if re.search(r"/(kap|del|vedlegg)", href):
        return "L-unit"
    if "/§" not in href:
        return "L-act"
    if re.search(rf"\b{ORD} {LEDDW} (?:bokstav \w+ |nr\. ?\d+ )?i $", before):
        return "L-lead"
    if re.match(r"\d", text):
        return "L-split"
    if re.match(r"[a-z]\b", after):
        return "L-attached"
    if re.match(rf" {ORD} (?:og|eller|til) ", after):
        return "L-tail-list"
    if re.match(rf" {ORD} {LEDDW}", after):
        return "L-tail-ledd"
    if re.match(r" (?:nr\.?|bokstav|litra) ", after):
        return "L-tail-sub"
    return "L-plain"


def main(corpus, out):
    rnd = random.Random(20261208)
    pools = {}  # (bucket, lang, kind) -> reservoir
    seen = {}

    def offer(item):
        key = (item["bucket"], "nn" if item["lang"] == "nn" else "nb", "lov" if item["kind"] == "lov" else "forskrift")
        seen[key] = seen.get(key, 0) + 1
        pool = pools.setdefault(key, [])
        if len(pool) < POOL:
            pool.append(item)
        else:
            j = rnd.randrange(seen[key])
            if j < POOL:
                pool[j] = item

    files = sorted(glob.glob(f"{corpus}/gjeldende-*/*/*.xml"))
    for f in files:
        act, kind, lang, root = R.load(f)
        rel = os.path.relpath(f, corpus)
        base = {"lang": lang, "kind": kind, "act": act, "file": rel}
        hj = root.find(".//dd[@class='basedOn']")
        if hj is not None:
            misc = root.find(".//dd[@class='miscInformation']")
            for a in hj.iter("a"):
                h = a.get("href")
                shown = next((" ".join("".join(m.itertext()).split()) for m in (misc.iter("a") if misc is not None else []) if m.get("href") == h), "")
                offer(dict(base, bucket="H", source="hjemmel", para="", unit="", xml_id="", href=h, before="", raw=h, after=shown, start=""))
        for b in R.blocks(root.find(".//main")):
            t = b.text
            masked = list(t)
            for s, e, h in b.links:
                masked[s:e] = "¤" * (e - s)
                if not re.match(r"(lov|forskrift)/", h):
                    continue
                before, after = t[max(0, s - 60):s], t[e:e + 60]
                offer(dict(base, bucket=link_bucket(h, t[s:e], before, after), source="link", para=b.para or "", unit=b.unit or "",
                           xml_id=b.xml_id or "", href=h, before=before, raw=t[s:e], after=after, start=s))
            masked = "".join(masked)
            for bucket, pat in TEXT.items():
                for m in re.finditer(pat, masked, re.I):
                    s, e = m.span()
                    if bucket == "T-ledd" and re.search(rf"(¤|§ ?[\w-]+|nr\. ?\d+|{LEDDW}) ?(,|og)? ?$", masked[max(0, s - 14):s], re.I):
                        continue  # a qualifier of the reference before it, not a reference of its own
                    offer(dict(base, bucket=bucket, source="text", para=b.para or "", unit=b.unit or "", xml_id=b.xml_id or "",
                               href="", before=t[max(0, s - 60):s], raw=t[s:e], after=t[e:e + 60], start=s))

    rows, per_act = [], {}

    def draw(cells, n):
        """Round-robin over the cells (so laws and forskrifter alternate), at most CAP_PER_ACT rows per act."""
        got, its = [], [iter(c) for c in cells]
        while its and len(got) < n:
            for it in list(its):
                item = next((x for x in it if per_act.get(x["act"], 0) < CAP_PER_ACT), None)
                if item is None:
                    its.remove(it)
                    continue
                per_act[item["act"]] = per_act.get(item["act"], 0) + 1
                got.append(item)
                if len(got) == n:
                    break
        return got

    for bucket, q in QUOTA.items():
        cells = {k: v[:] for k, v in sorted(pools.items()) if k[0] == bucket}
        for v in cells.values():
            rnd.shuffle(v)
        nn = [v for k, v in cells.items() if k[1] == "nn"]
        nb = [v for k, v in cells.items() if k[1] == "nb"]
        picked = draw(nn, round(q * 0.3))
        picked += draw(nb, q - len(picked))
        picked += draw(nn, q - len(picked))
        rows += picked

    cols = ["id", "bucket", "source", "lang", "kind", "act", "para", "unit", "xml_id", "href", "before", "raw", "after",
            "expected", "note", "file", "start"]
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, cols)
        w.writeheader()
        for i, r in enumerate(rows, 1):
            r = {k: (str(v).replace("\n", " ¦ ") if k in ("before", "raw", "after") else v) for k, v in r.items()}
            w.writerow(dict(r, id=f"C{i:03d}", expected="", note=""))
    print(f"{len(rows)} candidates -> {out}")
    for bucket in QUOTA:
        print(f"  {bucket:12} {sum(r['bucket'] == bucket for r in rows):3}  pool {sum(v for k, v in seen.items() if k[0] == bucket):>7,}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
