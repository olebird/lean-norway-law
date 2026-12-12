"""Lane B's done check: exact match of tools/refs_no.py against the labelled candidates.

Usage: python3 tests/refs/check.py [CORPUS] [--csv tests/refs/candidates.csv] [-v]
A row matches when the set of targets the parser gives for the marked words equals the `expected` set.
"""
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))
import refs_no as R  # noqa: E402

TITLES = R.load_titles(os.path.join(HERE, "..", "..", "data", "titles.jsonl"))


def compact(tg):
    """A target dict in the label syntax: (act, § or unit, path, punktum, range end)."""
    a = tg["act"] or ("name:" + tg["name"].lower() if tg.get("name") else "?")
    path = tg.get("path") or ""
    pk = f"punktum-{tg['punktum']}" if tg.get("punktum") is not None else ""
    end, e = "", tg.get("range_end")
    if e:
        if e.get("unit"):
            end = e["unit"]
        elif e.get("para") and e["para"] != tg.get("para"):
            end = e["para"]
        elif e.get("path") and e["path"] != path:
            end = e["path"]
        elif e.get("punktum") is not None:
            end = f"punktum-{e['punktum']}"
    return (a, tg.get("unit") or tg.get("para") or "", path, pk, end)


def parse_label(s, act):
    """'lov/x §3 ledd-1/bokstav-a punktum-2; . kap5' -> set of compact tuples. None for 'none'."""
    out = set()
    if s.strip().lower() == "none":
        return out
    for part in s.split(";"):
        toks = part.split()
        if not toks:
            continue
        a = toks[0]
        if a == ".":
            a = act
        elif a.startswith("name:"):
            ids = R.lookup(TITLES, a[5:])
            a = next(iter(ids)) if ids and len(ids) == 1 else a.lower()
        place = path = pk = end = ""
        for tok in toks[1:]:
            tok, _, z = tok.partition("..")
            if tok.startswith("§") or re.match(r"(kap|del|vedlegg)", tok) or re.match(r"a\d", tok):
                place = tok
            elif tok.startswith("punktum-"):
                pk = tok
            else:
                path = tok
            if z:
                if tok.startswith(("§", "kap")) or tok.startswith("punktum-"):
                    end = z
                else:  # 'ledd-1/bokstav-a..bokstav-c' or '..ledd-1/bokstav-c': complete the end from the start
                    zs, ps = z.split("/"), tok.split("/")
                    end = "/".join(ps[:len(ps) - len(zs)] + zs)
        out.add((a, place, path, pk, end))
    return out


def same(label, got):
    """Equal sets, where a parsed 'name:x' also matches a labelled act id that name points to."""
    if label == got:
        return True
    if len(label) != len(got):
        return False
    rest = set(label)
    for g in got:
        hit = next((l for l in rest if l == g or (g[0].startswith("name:") and l[1:] == g[1:]
                                                     and l[0] in (R.lookup(TITLES, g[0][5:]) or ()))), None)
        if hit is None:
            return False
        rest.discard(hit)
    return True


def parsed_for(row, corpus, cache):
    f = os.path.join(corpus, row["file"])
    if f not in cache:
        doc, _ = R.scan_doc(f, TITLES)
        cache.clear()
        cache[f] = doc
    doc = cache[f]
    if row["source"] == "hjemmel":
        return {compact(r["target"]) for r in doc.rows if r["source"] == "hjemmel" and r["href"] == row["href"]}
    start = int(row["start"])
    end = start + len(row["raw"])
    return {compact(r["target"]) for r in doc.rows
            if r["_span"] and r["from"]["xml_id"] == (row["xml_id"] or None) and r["_span"][0] < end and start < r["_span"][1]}


def main(argv):
    path = os.path.join(HERE, "candidates.csv")
    if "--csv" in argv:
        path = argv[argv.index("--csv") + 1]
    verbose = "-v" in argv
    args = [a for a in argv if not a.startswith("-") and a != path]
    corpus = args[0] if args else os.path.join(HERE, "..", "..", "corpus")
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    rows.sort(key=lambda r: r["file"])
    cache, ok, n, bad = {}, 0, 0, []
    for row in rows:
        if not row["expected"].strip():
            continue
        n += 1
        want = parse_label(row["expected"], row["act"])
        got = parsed_for(row, corpus, cache)
        if same(want, got):
            ok += 1
        else:
            bad.append((row, want, got))
    for row, want, got in sorted(bad, key=lambda x: x[0]["id"]):
        print(f"{row['id']} {row['bucket']}: {row['before'][-30:]}⟦{row['raw']}⟧{row['after'][:30]}")
        if verbose:
            print(f"    want {sorted(want)}\n    got  {sorted(got)}")
    print(f"{ok}/{n} exact ({ok / n:.1%})" if n else "no labelled rows yet")
    return ok, n


if __name__ == "__main__":
    main(sys.argv[1:])
