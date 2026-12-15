#!/usr/bin/env python3
"""How long the text around each issue has stood unchanged: results/ages.csv, one row per issue in mechanical.csv.

    python3 tools/ages.py [--corpus corpus] [--out out] [-o results/ages.csv]
    python3 tools/ages.py --selftest

`text_since` is a date since which the § holding the issue has not changed, so the words of the reference have been
in the law at least that long. It does not say how long the reference has been broken: Lovdata's open data holds only
today's text and dates few repeals (278 of 5,826 repeal marks), so that history builds up only from the weekly runs.

`how` says where the date comes from:
  change note    the latest date in the § change notes (`changesToParent`): the commencement date ("ikr. 1 jan
                 2006") when the note gives one, else the amending act's own date, which may be a little before
                 that act came into force. A date after the corpus was fetched (a change not in force yet) is skipped.
  act in force   the § has no note: the act's date in force (catalogue.jsonl)
  act changed    an issue in the act's header (hjemmel), not in a §: the act's last change in force (Lovdata's
                 `lastChangeInForce`), since the header may have changed with it
  act date       neither is given: the date in the act's id
Lean adds nothing here: these are dates read from notes, with nothing to prove.
"""
import argparse, csv, json, re, sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "mai": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10,
          "nov": 11, "des": 12}
DATE = re.compile(r"\b(\d{1,2})\.? (jan|feb|mar|apr|mai|jun|jul|aug|sep|okt|nov|des)[a-zæøå]*\.? (\d{4})\b", re.I)
ISO = re.compile(r"\d{4}-\d\d-\d\d")


def dates(text, upto):
    """The dates written in a change note ("24 juni 1994", "1 jan 2006"), up to `upto`."""
    ds = (f"{int(y):04d}-{MONTHS[m.lower()]:02d}-{int(d):02d}" for d, m, y in DATE.findall(text))
    return [d for d in ds if d <= upto]


def has(e, c):
    return c in (e.get("class") or "").split()


def scan(path, upto):
    """The latest change-note date of each § (legalArticle id) of one act, and the act's last change in force."""
    root = ET.parse(path).getroot()
    parent = {c: p for p in root.iter() for c in p}
    last = {}
    for e in root.iter():
        if not has(e, "changesToParent"):
            continue
        a = parent.get(e)
        while a is not None and not has(a, "legalArticle"):
            a = parent.get(a)
        ds = dates(" ".join(e.itertext()), upto)
        if a is not None and a.get("id") and ds:
            last[a.get("id")] = max([last.get(a.get("id"), "")] + ds)
    lc = next(((e.text or "").strip() for e in root.iter("dd") if has(e, "lastChangeInForce")), "")
    return last, lc if ISO.fullmatch(lc) and lc <= upto else None


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    ap.add_argument("--out", type=Path, default=ROOT / "out", help="catalogue.jsonl, structure.jsonl and faults.jsonl")
    ap.add_argument("-o", dest="dest", type=Path, default=ROOT / "results/ages.csv")
    a_ = ap.parse_args(argv)
    corpus, out, dest = a_.corpus, a_.out, a_.dest
    upto = (corpus / "FETCHED").read_text()[:10]
    cat = {r["id"]: r for r in map(json.loads, open(out / "catalogue.jsonl", encoding="utf-8"))}
    faults = {r["id"]: r for r in map(json.loads, open(out / "faults.jsonl", encoding="utf-8"))}
    issues = list(csv.DictReader(open(ROOT / "results/mechanical.csv", encoding="utf-8")))
    acts = {faults[r["id"]]["act"] for r in issues}
    xml_ids = {}   # (act, para) -> the xml ids of every copy of the §
    for line in open(out / "structure.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["kind"] == "paragraf" and r["act"] in acts:
            xml_ids.setdefault((r["act"], r["para"]), []).append(r["xml_id"])
    notes, changed = {}, {}
    for a in sorted(acts):
        notes[a], changed[a] = scan(corpus / cat[a]["file"], upto)
    rows, how = [], {}
    for r in issues:
        f = faults[r["id"]]
        a, para = f["act"], f.get("para")
        din = cat[a].get("date_in_force") or ""
        act_since = (din, "act in force") if ISO.fullmatch(din) and din <= upto else (a.split("/")[1][:10], "act date")
        if para:
            # every copy of a § with this designation: the latest date holds for whichever copy the issue is in
            got = [notes[a][x] for x in xml_ids.get((a, para), []) if x in notes[a]]
            since = (max(got), "change note") if got and max(got) >= act_since[0] else act_since
        else:
            since = (changed[a], "act changed") if changed[a] else act_since
        rows.append({"id": r["id"], "act": a, "para": para or "", "text_since": since[0], "how": since[1]})
    with open(dest, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, ["id", "act", "para", "text_since", "how"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    by = {}
    for x in rows:
        by[x["how"]] = by.get(x["how"], 0) + 1
    print(f"{len(rows)} issues in {dest}: {by}")


def selftest():
    upto = "2026-12-08"
    note = ("Endret ved lover 24 juni 1994 nr. 39, 13 juni 1997 nr. 44 (ikr. 1 jan 1999 iflg. res. 17 juli 1998 nr. "
            "615), 17 april 2020 nr. 28 (ikr. 1 juli 2020 iflg. res. 17 april 2020 nr. 818).")
    assert max(dates(note, upto)) == "2020-07-01", dates(note, upto)
    assert dates("Tilføyd ved forskrift 3 des. 2026 nr. 2 (ikr. 1 jan 2027).", upto) == ["2026-12-03"]
    assert dates("Endret ved lov 1 mars 2010 nr. 4.", upto) == ["2010-03-01"]
    last, lc = scan(ROOT / "fixtures/xml/nl-19880506-022.xml", upto)
    assert lc == "2022-03-01" and last and all(ISO.fullmatch(d) for d in last.values()), (last, lc)
    assert max(last.values()) <= upto
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main(sys.argv[1:])
