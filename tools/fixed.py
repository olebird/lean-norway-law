"""Which issues in a list of reported issues are gone from a fresh run, and why; which remain.

  python3 tools/fixed.py LIST.json [LIST.json ...] [--old-corpus DIR] [--since YYYY-MM-DD] [-o REPORT.md]
  python3 tools/fixed.py --selftest

A list is JSON with "issues" (ids, or objects with an "id") and a "date" or "sent". An issue's act, where, quote and
points_to come from the list itself when it has them, else from the newest results/mechanical.csv committed on any
branch that holds the list's ids; ids change, those four do not. The fresh run is results/mechanical.csv, out/ and
corpus/ as tools/refresh.sh leaves them. An issue remains if the fresh CSV has the same (act, where, quote,
points_to). For one that is gone, the fresh data says why:
  - the citing act left the open data, or its provision or the quoted words are gone: likely fixed;
  - the words are still there, but the place they cite now exists, or the target act was amended: maybe fixed;
  - nothing changed in the law there: not fixed, the pipeline changed.
An act was amended if its header (lastChangeInForce, lastChangedBy) differs from the one in --old-corpus, the data the
list was made from. Without it, if its last change came into force after --since (default: the earliest list date),
which misses amendments Lovdata adds to the open data late.
The report goes next to the first list, as fixed-<date the corpus was fetched>.md: which issues were reported is not
public, so keep it out of the repo.
"""
import argparse, collections, csv, datetime, html, io, json, os, re, subprocess, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PATH_SEGMENT = re.compile(r"^(ledd|avsnitt|nr|bokstav|romertall|punkt)-")
KEY = ("act", "where", "quote", "points_to")
LIVE = ("inForce", "elided")
LIKELY, MAYBE, NOT = "likely fixed", "maybe fixed: the target changed", "not fixed: the pipeline changed"


def norm(s):
    return " ".join((s or "").split())


def split_where(where):
    """'§7-1 ledd-2' -> ('§7-1', 'ledd-2'); '§1-7' -> ('§1-7', ''); 'ledd-1' -> (None, 'ledd-1')."""
    head, _, last = where.rpartition(" ")
    if PATH_SEGMENT.match(last):
        return head or None, last
    return where or None, ""


def target_place(points_to):
    """'lov/1 §9-2 ledd-1/nr-3' -> ('lov/1', '§9-2', 'ledd-1/nr-3'); None for a chapter or a whole act."""
    act, *rest = points_to.split(" ")
    para = next((x for x in rest if x.startswith("§")), None)
    path = next((x for x in rest if PATH_SEGMENT.match(x)), "")
    return (act, para, path) if para and len(rest) == (2 if path else 1) else None


def committed(ids):
    """The rows of the newest committed results/mechanical.csv that holds the most of these ids (none: None, {})."""
    revs = subprocess.run(["git", "-C", ROOT, "log", "--all", "--format=%H", "--", "results/mechanical.csv"],
                          capture_output=True, text=True, check=True).stdout.split()
    best = (0, None, {})
    for rev in revs:
        text = subprocess.run(["git", "-C", ROOT, "show", f"{rev}:results/mechanical.csv"],
                              capture_output=True, text=True, check=True).stdout
        rows = {r["id"]: r for r in csv.DictReader(io.StringIO(text))}
        n = sum(i in rows for i in ids)
        if n > best[0]:
            best = (n, rev, rows)
        if n == len(ids):
            break
    return best[1], best[2]


def header(corpus, cat, act):
    """lastChangeInForce and lastChangedBy from the act's XML header."""
    try:
        with open(os.path.join(corpus, cat[act]["file"]), encoding="utf-8") as f:
            head = f.read(20000)
    except (KeyError, FileNotFoundError):
        return None, None
    when = re.search(r'<dd class="lastChangeInForce">([^<]*)', head)
    by = re.search(r'<dd class="lastChangedBy">(.*?)</dd>', head, re.S)
    return (when.group(1).strip() if when else None), (norm(re.sub(r"<[^>]+>", " ", by.group(1))) if by else None)


def act_text(corpus, cat, act):
    """The act's whole text, tags dropped: the structure leaves out some words a reference can sit in (a title, a
    line between a § heading and its first ledd)."""
    with open(os.path.join(corpus, cat[act]["file"]), encoding="utf-8") as f:
        return norm(html.unescape(re.sub(r"<[^>]+>", " ", f.read())))


def why(r, cat, nodes, amended, text):
    """(verdict, reasons) for an issue that is gone. nodes: (act, para) -> [(path, status, words)];
    amended(act) -> a description or None; text(act) -> the act's whole text."""
    act, target = r["act"], (r["points_to"].split(" ")[0] or None)
    reasons = []
    if act not in cat:
        return LIKELY, ["the act is no longer in the open data"]
    if amended(act):
        reasons.append(f"act amended ({amended(act)})")
    if "hjemmel" in r.get("issue", ""):
        t = r["points_to"].replace(" ", "/")
        if not any(h == t or h.startswith(t + "/") for h in cat[act].get("hjemmel", [])):
            return LIKELY, reasons + ["the hjemmel no longer names it"]
        reasons.append("hjemmel unchanged")
    else:
        para, path = split_where(r["where"])
        rows = nodes.get((act, para), [])
        here = [x for x in rows if x[0] == path]
        if para and not here:
            return LIKELY, reasons + [f"{r['where']} is gone"]
        if here and all(x[1] == "repealed" for x in here):
            return LIKELY, reasons + [f"{r['where']} is repealed"]
        words = norm(" ".join(x[2] for x in rows if x[0] == path or x[0].startswith(path + "/") or not path))
        if norm(r["quote"]) in words:
            reasons.append("quoted words unchanged")
        elif norm(r["quote"]) in text(act):
            reasons.append("quoted words still in the act")
        else:
            return LIKELY, reasons + ["the quoted words are gone from the act"]
    t = target_place(r["points_to"])
    if t and any(x[0] == t[2] and x[1] in LIVE for x in nodes.get(t[:2], [])):
        return MAYBE, reasons + [f"{r['points_to']} is there now"]
    if target and target != act and amended(target):
        return MAYBE, reasons + [f"target act amended ({amended(target)})"]
    return NOT, reasons


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("lists", nargs="+")
    ap.add_argument("--old-corpus", help="the corpus the lists were made from, to tell which acts were amended")
    ap.add_argument("--since", help="date the reported data was fetched (default: the earliest list date)")
    ap.add_argument("--csv", default=os.path.join(ROOT, "results", "mechanical.csv"))
    ap.add_argument("--out", default=os.path.join(ROOT, "out"), help="fresh catalogue.jsonl and structure.jsonl")
    ap.add_argument("--corpus", default=os.path.join(ROOT, "corpus"))
    ap.add_argument("-o", dest="report")
    a = ap.parse_args(argv)

    lists = []
    for p in a.lists:
        d = json.load(open(p, encoding="utf-8"))
        lists.append((os.path.basename(p), d.get("date") or d.get("sent"),
                      [{"id": x} if isinstance(x, str) else x for x in d["issues"]]))
    since = a.since or min(l[1] for l in lists if l[1])
    fetched = open(os.path.join(a.corpus, "FETCHED")).read().split()[0]

    fresh = list(csv.DictReader(open(a.csv, encoding="utf-8")))
    by4 = {(r["act"], r["where"], r["quote"], r["points_to"]): r for r in fresh}
    by3 = collections.defaultdict(list)
    by_aqp = collections.defaultdict(list)
    for r in fresh:
        by3[r["act"], r["where"], r["quote"]].append(r)
        by_aqp[r["act"], r["quote"], r["points_to"]].append(r)
    cat = {c["id"]: c for c in map(json.loads, open(os.path.join(a.out, "catalogue.jsonl"), encoding="utf-8"))}
    heads = {}

    def amended(act):
        if act not in heads:
            heads[act] = header(a.corpus, cat, act), a.old_corpus and header(a.old_corpus, cat, act)
        (when, by), old = heads[act]
        changed = old != (when, by) if a.old_corpus else bool(when) and when[:10] > since
        return f"last change in force {when}, by {by}" if changed else None

    texts = {}

    def text(act):
        if act not in texts:
            texts[act] = act_text(a.corpus, cat, act)
        return texts[act]

    reported = []
    for name, date, entries in lists:   # the committed CSV also says which issues were already there then
        rev, rows = committed([e["id"] for e in entries])
        then = {tuple(x[k] for k in KEY) for x in rows.values()}
        reported.append((name, date, rev, then, [e if all(k in e for k in KEY) else rows.get(e["id"], e)
                                                 for e in entries]))
    acts = {x for *_, rs in reported for r in rs if "act" in r for x in (r["act"], r["points_to"].split(" ")[0])}
    nodes = collections.defaultdict(list)
    for line in open(os.path.join(a.out, "structure.jsonl"), encoding="utf-8"):
        s = json.loads(line)
        if s["act"] in acts and s["kind"] != "kapittel":
            words = " ".join(v for v in (s["title"], s["text"], s["tail"]) if v)
            nodes[s["act"], s["para"]].append((s["path"], s["status"], words))

    out = [f"# Reported issues: fixed or not\n",
           f"Fresh data fetched {fetched}; reported data from {since}. Made by `tools/fixed.py` on "
           f"{datetime.date.today()}: a mechanical check, AI-checked, not checked by a person. An issue remains if the "
           f"fresh `results/mechanical.csv` has the same act, where, quote and points_to. An act counts as amended if "
           + (f"its header differs from the one in `{a.old_corpus}`.\n" if a.old_corpus else
              f"its last change came into force after {since} (this misses amendments Lovdata adds late).\n")]
    check = collections.Counter()
    for name, date, rev, then, rows in reported:
        gone, kept = [], []
        for r in rows:
            if "act" not in r:
                kept.append((r, None, "id not in any committed results/mechanical.csv, on any branch"))
                continue
            now = by4.get((r["act"], r["where"], r["quote"], r["points_to"]))
            if now:
                kept.append((r, now, ""))
                para, path = split_where(r["where"])
                if "hjemmel" not in r.get("issue", ""):   # the method's own check: a kept issue's words are there
                    q = norm(r["quote"])
                    check["in the structure" if q in norm(" ".join(x[2] for x in nodes.get((r["act"], para), [])))
                          else "only in the XML" if q in text(r["act"]) else "nowhere"] += 1
            # the same words now flagged as pointing elsewhere, or the same citation at another place (renumbered),
            # unless that issue was already there then: a sibling's survival says nothing about this one
            elif now := next((x for x in by3[r["act"], r["where"], r["quote"]] + by_aqp[r["act"], r["quote"],
                              r["points_to"]] if tuple(x[k] for k in KEY) not in then), None):
                kept.append((r, now, f"still flagged, at {now['where'] or 'the act'}, pointing to {now['points_to']} "
                                     f"({now['found']})"))
            else:
                gone.append((r, *why(r, cat, nodes, amended, text)))
        verdicts = collections.Counter(v for _, v, _ in gone)
        kept = [(r, now, "; ".join(x for x in (note, r.get("act") in cat and amended(r["act"]) and
                                               f"act amended ({amended(r['act'])}), still flagged") if x))
                for r, now, note in kept]
        still = sum("act amended" in note for *_, note in kept)
        out.append(f"## {name} ({date}): {len(rows)} issues, {len(gone)} gone, {len(kept)} remain\n")
        if rev:
            out.append(f"Issues then: `results/mechanical.csv` at commit {rev[:7]}.\n")
        out += [f"- gone, {v}: {n}" for v, n in verdicts.most_common()]
        out += [f"- remain although the act was amended: {still}", ""]
        if gone:
            out += ["### Gone\n", "| id | act | where | quote | verdict | why |", "|---|---|---|---|---|---|"]
            out += [f"| {r['id']} | {r['act']} | {r['where']} | {cell(r['quote'])} | {v} | {'; '.join(w)} |"
                    for r, v, w in gone] + [""]
        out += ["### Remain\n", "| id | id now | act | where | quote | note |", "|---|---|---|---|---|---|"]
        out += [f"| {r['id']} | {now['id'] if now else ''} | {r.get('act', '')} | {r.get('where', '')} | "
                f"{cell(r.get('quote', ''))} | {note} |" for r, now, note in kept] + [""]
        print(f"{name}: {len(rows)} issues, {len(gone)} gone {dict(verdicts)}, {len(kept)} remain ({still} although "
              f"the act was amended)")
    out.append(f"Method check, on the issues that remain (not hjemmel): the quote is in the fresh structure's text for "
               f"{check['in the structure']}, only in the act's XML for {check['only in the XML']}, and "
               f"nowhere for {check['nowhere']}. Nowhere should be 0: it would mean \"words gone\" can be wrong.\n")
    print(f"method check: {dict(check)}")
    report = a.report or os.path.join(os.path.dirname(os.path.abspath(a.lists[0])), f"fixed-{fetched[:10]}.md")
    with open(report, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print(f"wrote {report}")


def cell(s):
    return s.replace("|", "\\|")


def selftest():
    cat = {"a": {"hjemmel": ["l/§3"]}, "l": {}}
    nodes = {("a", "§1"): [("", "inForce", "Tittel"), ("ledd-1", "inForce", "etter § 9 første ledd")]}
    issue = {"act": "a", "where": "§1 ledd-1", "quote": "§ 9  første ledd", "points_to": "l §9 ledd-1", "issue": "x"}
    never, text = lambda act: None, lambda act: "Tittel etter § 9 første ledd og § 7"
    assert split_where("§7-1 ledd-2/nr-3") == ("§7-1", "ledd-2/nr-3") and split_where("") == (None, "")
    assert why(issue, cat, nodes, never, text) == (NOT, ["quoted words unchanged"])
    assert why(issue, cat, nodes, lambda act: act == "l" and "x", text)[0] == MAYBE
    assert why(issue, cat, {**nodes, ("l", "§9"): [("ledd-1", "inForce", "")]}, never, text)[0] == MAYBE
    assert why(issue, cat, {**nodes, ("l", "§9"): [("ledd-1", "repealed", "")]}, never, text)[0] == NOT
    assert target_place("l §9 ledd-1/nr-3") == ("l", "§9", "ledd-1/nr-3") and target_place("l kap5") is None
    assert why({**issue, "quote": "§ 8"}, cat, nodes, never, text)[0] == LIKELY
    assert why({**issue, "quote": "§ 7"}, cat, nodes, never, text) == (NOT, ["quoted words still in the act"])
    assert why({**issue, "where": "", "quote": "§ 7"}, cat, nodes, never, text)[0] == NOT   # text outside any §
    assert why({**issue, "where": "§1 ledd-2"}, cat, nodes, never, text)[0] == LIKELY
    assert why({**issue, "act": "b"}, cat, nodes, never, text)[0] == LIKELY
    h = {**issue, "where": "", "issue": "Legal basis (hjemmel) is a repealed provision", "points_to": "l §3"}
    assert why(h, cat, nodes, never, text)[0] == NOT
    assert why({**h, "points_to": "l §4"}, cat, nodes, never, text)[0] == LIKELY
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main(sys.argv[1:])
