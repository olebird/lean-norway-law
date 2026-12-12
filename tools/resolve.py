"""Resolve lane B's references against lane A's structure and run the mechanical checks (PLAN I1, SCHEMA 6 and 7).

  python3 tools/resolve.py out/i1      # reads catalogue, structure and refs .jsonl there (and corpus/ for §§ in a
                                       # vedlegg, which the structure leaves out); writes
                                       # refs.resolved.jsonl and faults.jsonl there, and results/mechanical.csv
  python3 tools/resolve.py --selftest  # tests/lean rows: every outcome the Lean tests state comes out the same

Issues are only taken from text in force, in documents that are not amending acts ("§ 7 oppheves" points at a
repealed § on purpose). Each issue has a `confidence` (SCHEMA 7), how likely it is an error that needs fixing: `high`
(a § numbered twice), `medium` (a cited §, ledd or item missing: about a third real, needs reading) or `low` (among
them every hjemmel issue and every reference to a repealed provision: true, but Lovdata says they need no fix).
"""
import collections, csv, hashlib, json, os, re, sys

LIST = ("nr-", "bokstav-", "romertall-", "punkt-")
LIVE = ("inForce", "elided")
HISTORY_TITLE = re.compile(r"ikraft|overgang|oppheving|opphevelse|endring", re.I)   # commencement, transition, repeal
HISTORY_TEXT = re.compile(r"\b(dagjeldende|dagjeldande|oppheves|opphevet|oppheva|lød|tidligere)\b", re.I)
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
PLAIN = {  # the issue in plain words, for the CSV
    "danglingRef": "Refers to a provision that does not exist",
    "refToRepealed": "Refers to a repealed provision",
    "refToFuture": "Refers to a provision not yet in force",
    "invalidHjemmel": "Legal basis (hjemmel) is missing or repealed",
    "duplicateDesignation": "Same number used twice",
    "skippedDesignation": "Numbering skips a number or letter",
    "numeratorMismatch": "Ledd numbered out of order",
}


SPLIT = {  # the same kind, said more exactly by what was found
    ("danglingRef", "missingPara"): "Refers to a § that does not exist",
    ("danglingRef", "missingSub"): "Refers to a ledd, number or letter that does not exist",
    ("danglingRef", "missingUnit"): "Refers to a chapter or part that does not exist",
    ("danglingRef", "absent"): "Refers to a § the act no longer has",
    ("danglingRef", "notInCorpus"): "Refers to a law that is not in force",
    ("invalidHjemmel", "notInCorpus"): "Legal basis (hjemmel) is a law that is not in force",
    ("invalidHjemmel", "repealed"): "Legal basis (hjemmel) is a repealed provision",
    ("invalidHjemmel", "missingPara"): "Legal basis (hjemmel) is a § that does not exist",
}


def loose(path):
    """A path without the levels lists drop: a ledd or avsnitt below the first level ("nr. 1 andre ledd bokstav d"
    is nr-1/bokstav-d, since paragraphs inside a list item are not modelled; a list split by a paragraph sits under
    avsnitt-N)."""
    segs = path.split("/")
    return "/".join(segs[:1] + [x for x in segs[1:] if not re.fullmatch(r"(ledd|avsnitt)-\d+", x)])


def best(statuses):
    """SCHEMA 6, rows that share a place: ok if any is live, else future if any is, else repealed."""
    return "ok" if any(s in LIVE for s in statuses) else "future" if "future" in statuses else "repealed"


def unit_key(u):
    """kapVI, kapvi and kap6 are the same chapter, kap3A and kap3a too. Only i, v, x and l count as roman numerals,
    so a chapter C or D stays a letter."""
    u = (u or "").lower()
    m = re.fullmatch(r"(kap|del)([ivxl]+)", u)
    if not m:
        return u
    n = [ROMAN[c] for c in m.group(2).upper()]
    return m.group(1) + str(sum(-a if a < b else a for a, b in zip(n, n[1:] + [0])))


class Corpus:
    def __init__(self, catalogue, structure, corpus=None):
        self.cat = {d["id"]: d for d in catalogue}
        self.places = collections.defaultdict(set)   # (act, para, path) -> statuses
        self.paths = collections.defaultdict(list)   # (act, para) -> paths below the paragraf
        self.units = collections.defaultdict(lambda: collections.defaultdict(set))  # act -> unit -> statuses
        self.xml = {}                                # (act, xml_id) -> (para, path)
        self.amends = set()                          # (act, para) a future amendment adds
        self.pcase = {}                              # (act, para lower-cased) -> para as written
        self.rows = []                               # (act, para, path, kind, label, status, unit) for the checks
        self.numbered = {}                           # (act, para, "2") -> the ledd whose words start "2." or "(2)"
        self.loose = {}                              # (act, para, loose(path)) -> path
        self.history = set()                         # (act, para) or (act, para, path) about repeal, transition, commencement
        self.corpus, self.names = corpus, {}         # act -> every data-name="§…" in its source file
        for d in structure:
            a, p, path, k = d["act"], d["para"], d["path"], d["kind"]
            self.cat.setdefault(a, {"id": a})
            if k == "kapittel":
                self.units[a][unit_key(d["label"])].add(d["status"])
                if d.get("xml_id"):
                    self.xml[(a, d["xml_id"])] = (None, "")
                continue
            self.places[(a, p, path)].add(d["status"])
            if k == "paragraf" and HISTORY_TITLE.search(d.get("title") or ""):
                self.history.add((a, p))
            if HISTORY_TEXT.search(d.get("text") or ""):
                self.history.add((a, p, path))
            if p and not path:
                self.pcase.setdefault((a, p.lower()), p)
            if path:
                self.paths[(a, p)].append(path)
                self.loose.setdefault((a, p, loose(path)), path)
            m = re.match(r"\s*\(?(\d+)[.)]\s", d.get("text") or "") if k == "ledd" and "/" not in path else None
            if m:
                self.numbered.setdefault((a, p, m.group(1)), path)
            if d.get("xml_id"):
                self.xml.setdefault((a, d["xml_id"]), (p, path))
            if d.get("amends") and k == "paragraf":
                self.amends.add((d["amends"], p))
            self.rows.append((a, p, path, k, d["label"], d["status"], d.get("unit")))

    def in_source(self, a, p):
        """The § is in the act's XML though not in the structure: it sits in a vedlegg (SCHEMA 9: not read)."""
        f = self.cat[a].get("file")
        if not (self.corpus and f):
            return False
        if a not in self.names:
            with open(os.path.join(self.corpus, f), encoding="utf-8") as x:
                self.names[a] = {n.lower() for n in re.findall(r'data-name="(§[^"]+)"', x.read())}
        return p.lower() in self.names[a]

    def where(self, frm):
        """`from` as (act, para, path): given, or found from xml_id, stepping up to the nearest node the structure has."""
        a = frm["act"]
        if "para" in frm:
            return a, frm["para"], frm.get("path") or ""
        x = frm.get("xml_id")
        while x:
            if (a, x) in self.xml:
                return (a,) + self.xml[(a, x)]
            x = x.rpartition("-")[0].rpartition("-")[0]   # drop one "-word-N"
        return a, None, ""

    def ledds(self, a, p):
        return [int(q[5:]) for q in self.paths[(a, p)] if re.fullmatch(r"ledd-\d+", q)]

    def relative(self, word, a, p, frm):
        """rel:forrige-ledd etc. as a real path, or None when the words don't say which."""
        head, _, rest = word[4:].partition("/")
        fa, fp, fpath = frm
        m = re.match(r"ledd-(\d+)", fpath) if (fa, fp) == (a, p) else None
        n = int(m.group(1)) if m else None
        has = self.ledds(a, p)
        if head == "siste-ledd":
            n = max(has) if has else 0
        elif head == "dette-ledd":
            n = n if n else (0 if (fa, fp) == (a, p) and not has else None)
        elif head == "forrige-ledd":
            n = n - 1 if n and n > 1 else None
        elif head == "neste-ledd":
            n = n + 1 if n else None
        else:
            n = None
        if n is None:
            return None
        return "/".join(x for x in ((f"ledd-{n}" if n else ""), rest) if x)

    def place(self, a, p, path):
        """Statuses at a place, trying the ways a citation leaves a level out; (statuses, path found) or (None, None)."""
        if self.places.get((a, p, path)):
            return self.places[(a, p, path)], path
        last = path.rpartition("/")[2]
        if re.match(r"(nr|bokstav)-", last):   # an <ol> with no type is a punkt list: "nr. 5" is punkt-5 there
            s, found = self.place(a, p, path[:len(path) - len(last)] + "punkt-" + last.partition("-")[2])
            if s:
                return s, found
        m = re.fullmatch(r"nr-(\d+)(/.*)?", path)   # "§ 5 nr. 2 bokstav c" where the § numbers its ledd "2." and
        if m and not any(q.startswith(("nr-", "punkt-")) for q in self.paths[(a, p)]):   # has no list of its own
            led = self.numbered.get((a, p, m.group(1))) or f"ledd-{m.group(1)}"
            if self.places.get((a, p, led)):
                return self.place(a, p, led + (m.group(2) or ""))
        if path.startswith(LIST):    # "§ 3 bokstav b" where the list sits in a ledd
            hit = [q for q in self.paths[(a, p)] if re.fullmatch(r"ledd-\d+/" + re.escape(path), q)]
            if hit:
                return set().union(*(self.places[(a, p, q)] for q in hit)), hit[0]
        if path.startswith("ledd-1") and not self.ledds(a, p):   # "første ledd" of a § with one, unmarked ledd
            rest = path[7:]
            if self.places.get((a, p, rest)):
                return self.places[(a, p, rest)], rest
        found = self.loose.get((a, p, loose(path)))   # "bokstav c annet ledd", a list under avsnitt-N
        if found:
            return self.places[(a, p, found)], found
        return None, None

    def resolve(self, t, frm):
        """(outcome, target with the real path) for one target; SCHEMA 6. A live place in an act not in force yet
        is future: the act's status counts too."""
        o, t = self.place_of(t, frm)
        st = self.cat.get(t.get("act"), {}).get("status", "inForce")
        return (st if o == "ok" and st not in LIVE else o), t

    def place_of(self, t, frm):
        a = t.get("act")
        if not a or t.get("name"):
            return "ambiguous", t
        if a not in self.cat:
            return "notInCorpus", t
        if t.get("unit"):
            s = self.units[a].get(unit_key(t["unit"]))
            return (best(s) if s else "missingUnit"), t
        p, path = t.get("para"), t.get("path") or ""
        if path.startswith("rel:"):
            p = p or frm[1]
            path = self.relative(path, a, p, frm) if p else None
            if path is None:
                return "unresolved", t
            t = dict(t, para=p, path=path)
        if not p:   # the act itself; "første ledd" outside any § names no place
            return ("unresolved" if path else "ok"), t
        if "/" in p or not p.startswith("§") and not re.match(r"a\d", p):   # an embedded instrument, a table, an anchor
            return "unresolved", t
        p = p.rstrip(".")
        p = self.pcase.get((a, p.lower()), p)                         # §68a is §68A
        t = dict(t, para=p)
        top = self.places.get((a, p, ""))
        if not top and unit_key(p) in self.units[a]:                  # a § number that names a section of §§
            return best(self.units[a][unit_key(p)]), dict(t, unit=p, para=None)
        m = re.fullmatch(r"bokstav-(\w)", path)
        if m and (a, (p + m.group(1)).lower()) in self.pcase:          # "§ 4a" read as § 4 bokstav a
            p = self.pcase[(a, (p + m.group(1)).lower())]
            return best(self.places[(a, p, "")]), dict(t, para=p, path="")
        m = re.fullmatch(r"(§[\d-]+)([a-z])", p)
        if not top and m and self.places.get((a, m.group(1), "")):     # "§ 3 d" read as §3d: § 3 bokstav d
            s, found = self.place(a, m.group(1), "/".join(x for x in (f"bokstav-{m.group(2)}", path) if x))
            if s:
                return best(s), dict(t, para=m.group(1), path=found)
        if not top:
            if self.cat[a].get("drops_repealed"):
                return "absent", t
            if (a, p) in self.amends:
                return "future", t
            return ("unresolved" if self.in_source(a, p) else "missingPara"), t
        if not path:
            return best(top), t
        s, found = self.place(a, p, path)
        if s:
            o, segs = best(s), found.split("/")
            for i in range(1, len(segs)):   # a node under a repealed or future ledd shares its status
                up = best(self.places.get((a, p, "/".join(segs[:i]))) or {"inForce"})
                o = up if o == "ok" else o
            return (best(top) if best(top) != "ok" else o), dict(t, path=found)
        return ("missingSub" if best(top) == "ok" else best(top)), t


def targets(t):
    """A range is two targets, start and end (SCHEMA 6); what lies between is not checked in v1."""
    if not t:   # the words name no one place (SCHEMA 6: ambiguous)
        return [{"act": None}]
    e = t.get("range_end")
    if not e:
        return [t]
    start = {k: v for k, v in t.items() if k != "range_end"}
    if e.get("unit"):
        end = {"act": t.get("act"), "unit": e["unit"], "para": None, "path": "", "punktum": None}
    else:
        end = {"act": t.get("act"), "para": e.get("para") or t.get("para"), "path": e.get("path") or "",
               "punktum": e.get("punktum")}
        if t.get("name"):
            end["name"] = t["name"]
    if (end.get("unit"), end["para"], end["path"]) == (start.get("unit"), start.get("para"), start.get("path") or ""):
        return [start]
    return [dict(start, range="start"), dict(end, range="end")]


def reference_faults(c, refs, stats):
    """Resolved refs (yielded) and the reference issues they show (appended to the returned list)."""
    out, seen, nth = [], set(), collections.Counter()
    for r in refs:
        frm = c.where(r["from"])
        stats["from not placed" if r["source"] != "hjemmel" and frm[1] is None else "from placed"] += 1
        a = frm[0]
        doc = c.cat.get(a, {})
        live = (doc.get("status") != "future" and not doc.get("amending")
                and (frm[1] is None or best(c.places.get((a, frm[1], frm[2])) or c.places.get((a, frm[1], ""))
                                            or {"inForce"}) == "ok"))
        for t in targets(r["target"]):
            words = (a, frm[1], frm[2], r["source"], r["raw"])
            n, nth[words] = nth[words], nth[words] + 1   # which target read from these words here: 0, 1, ...
            o, t = c.resolve(t, frm)
            stats[f"outcome {o}"] += 1
            row = dict(r, **{"from": {"act": a, "para": frm[1], "path": frm[2]}}, target=t, outcome=o)
            yield row
            kind, conf, note = issue(r["source"], o, t)
            if not kind:
                continue
            if conf != "low" and r["source"] == "text" and implicit(r["raw"], t, frm):
                conf, note = "low", "found in plain text with no act named: it may belong to an act mentioned nearby"
            if conf != "low" and frm[1] is None and r["source"] != "hjemmel":
                conf, note = "low", "found in text outside any §"
            if conf != "low" and o == "missingPara" and t.get("act") != a and c.places.get((a, t.get("para"), "")):
                conf, note = "low", f"this act has its own {t.get('para')}; the words may mean that one"
            if conf != "low" and HISTORY_TITLE.search(re.sub(r"\bendring", "", doc.get("title") or "")):
                conf, note = "low", "the act is about transition or commencement, where old §§ are named on purpose"
            if conf != "low" and ((a, frm[1]) in c.history or (a, frm[1], frm[2]) in c.history):
                conf, note = "low", "the § is about repeal, transition or commencement, where old §§ are named on purpose"
            if not live:
                stats["issues left out: amending act or text not in force"] += 1
                continue
            key = (a, frm[1], frm[2], kind, t.get("act"), t.get("unit"), t.get("para"), t.get("path"))
            if key in seen:
                continue
            seen.add(key)
            # the structure alone settles these outcomes, so Lean's kernel checks the fault (`lake build Corpus`); not
            # when the status comes from a chapter (units are not in the Lean structure) or from an amending act
            # that adds the § later (the § is not in the structure yet)
            basis = "proved" if o in ("missingPara", "absent", "missingSub") or (
                o in ("repealed", "future") and not t.get("unit") and (t["act"], t.get("para"), "") in c.places
            ) else "mechanical"
            out.append({"id": issue_id(*words, n), "family": "reference", "kind": kind, "basis": basis, "confidence": conf,
                        "act": a, "para": frm[1], "path": frm[2], "quote": r["raw"],
                        "evidence": {"target": t, "outcome": o}, "note": note})
    reference_faults.found = out


def implicit(raw, t, frm):
    """The words name no act ("§ 3-7", "kapittel 8") or no § ("tredje ledd"), so the parser took the ones it is in."""
    if t.get("act") != frm[0]:
        return False
    if "§" not in raw and t.get("para") == frm[1]:
        return True
    return bool(re.match(r"\s*(§|kap)", raw, re.I)
                and not re.search(r"\b(denne|dette|loven|lova|lovens|forskriften|forskrifta|forskriftens)\b", raw, re.I))


# Lovdata (forskrifter, 10 December 2026): both are true, but neither needs fixing
HJEMMEL_NOTE = "Lovdata: the hjemmel field keeps the hjemmel from when the act was made, so this is not necessarily an error"
REPEALED_NOTE = "Lovdata: a reference to a repealed provision does not have to be fixed"


def issue(source, o, t):
    """(kind, confidence, note) for one resolved target, or (None, None, None). `confidence` is how likely the issue
    is an error that needs fixing (SCHEMA 7)."""
    hj = source == "hjemmel"
    if o == "missingUnit":
        return (("invalidHjemmel" if hj else "danglingRef"), "low",
                "chapters inside annexes and some part names are not read; check by hand")
    if o in ("missingPara", "missingSub"):
        if hj:
            return "invalidHjemmel", "low", HJEMMEL_NOTE
        return ("danglingRef", "medium",   # AI checks: a third are real; most misses are a misread citation
                "the target is missing from the structure, but such citations are often misread: needs reading")
    if o == "repealed":
        return ("invalidHjemmel", "low", HJEMMEL_NOTE) if hj else ("refToRepealed", "low", REPEALED_NOTE)
    if o == "future":
        return ("invalidHjemmel" if hj else "refToFuture"), "low", "the provision exists but is not in force yet"
    if o == "absent":
        return ("invalidHjemmel" if hj else "danglingRef"), "low", "the act leaves out its repealed §§, so this may be one"
    if o == "notInCorpus" and (t.get("act") or "").startswith("lov/"):
        return (("invalidHjemmel" if hj else "danglingRef"), "low",
                "the law is not in Lovdata's set of laws in force: repealed or spent (a transitional rule may keep it alive)")
    return None, None, None


def numbering_faults(c):
    """Duplicate and skipped numbers, and ledd whose own number is not their place (SCHEMA 7, numbering)."""
    out = []
    rows = [r for r in c.rows if r[5] != "future" and r[1] and r[1].startswith("§")
            and not c.cat.get(r[0], {}).get("amending")]
    # same § twice in one chapter (numbering that restarts per chapter is not a fault)
    n = collections.Counter((a, p, u) for a, p, path, k, *_, u in rows if k == "paragraf")
    for (a, p, u), k in n.items():
        if k > 1:
            out.append(numbering(a, p, "", "duplicateDesignation", "high", p, {}, f"{k} paragrafs are numbered {p}"))
    # a list that skips: a, b, d / 1, 2, 4 (only lists that start at a or 1 and are plain letters or numbers)
    lists = collections.defaultdict(list)
    for a, p, path, k, label, st, _ in rows:
        if k in ("nr", "bokstav"):
            lists[(a, p, path.rpartition("/")[0], k)].append((label, path, st))
    for (a, p, parent, k), items in lists.items():
        if any(st == "elided" for *_, st in items):
            continue
        if k == "nr" and all(re.fullmatch(r"\d+", l) for l, *_ in items):
            nums = [int(l) for l, *_ in items]
        elif k == "bokstav" and all(re.fullmatch(r"[a-z]", l) for l, *_ in items):
            nums = [ord(l) - 96 for l, *_ in items]
        else:
            continue
        if nums[0] != 1:
            continue
        for (x, (_, before, _)), (y, (_, after, _)) in zip(zip(nums, items), zip(nums[1:], items[1:])):
            if y == x + 2 and x + 1 not in nums:   # 1, 3, 2, 4 is out of order, not a skip
                gap = str(x + 1) if k == "nr" else chr(x + 97)
                out.append(numbering(a, p, after, "skippedDesignation", "low", f"{k} {gap}",
                                     {"before": before, "skipped": f"{parent}/{k}-{gap}".lstrip("/"), "after": after},
                                     "an item may have been repealed and left out of the text"))
    # a § that skips a number inside one chapter: §5, §7 (§ 6 neither present nor marked repealed)
    seq = collections.defaultdict(list)
    for a, p, path, k, label, st, u in rows:
        m = re.fullmatch(r"§(\d+-)?(\d+)", p) if k == "paragraf" else None
        if m and not c.cat.get(a, {}).get("drops_repealed"):
            seq[(a, u, m.group(1) or "")].append((int(m.group(2)), p))
    have = {(a, p) for a, p, path, k, *_ in c.rows if k == "paragraf"}
    for (a, u, pre), ps in seq.items():
        for (x, px), (y, py) in zip(ps, ps[1:]):
            if y == x + 2 and (a, f"§{pre}{x + 1}") not in have:   # not when the § sits in another chapter
                gap = f"§{pre}{x + 1}"
                out.append(numbering(a, py, "", "skippedDesignation", "low", gap,
                                     {"before": px, "skipped": gap, "after": py},
                                     "Lovdata sometimes leaves out a repealed §; check the act's history"))
    # a numbered ledd whose number is not its place: "(3)" as the second ledd
    for a, p, path, k, label, st, _ in rows:
        if k == "ledd" and "/" not in path and label and label.isdigit() and label != path[5:]:
            out.append(numbering(a, p, path, "numeratorMismatch", "low", f"({label})", {"label": label},
                                 f"ledd {path[5:]} is numbered ({label}); an unnumbered paragraph or table note "
                                 "in between is also counted as a ledd, which shifts the count"))
    return out


def issue_id(act, para, path, source, quote, n=0):
    """The same issue keeps its id from run to run, and when the parser reads its words another way: a hash of where
    the words are (the place, and `source`: text, link or the hjemmel field), the words, and which of the targets read
    from them it is (n: "§ 17-3 fjerde og sjette ledd" is two). Never of the kind or the target, which are readings."""
    key = [act, para, path, source, quote, n]
    return "M" + hashlib.sha1(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:8]


def numbering(a, p, path, kind, conf, quote, ev, note):
    return {"id": issue_id(a, p, path, None, quote), "family": "numbering", "kind": kind, "basis": "proved", "confidence": conf,   # the structure proves it
            "act": a, "para": p, "path": path, "quote": quote, "evidence": ev, "note": note}


def lovdata_url(act, para=None):
    return f"https://lovdata.no/{act}" + (f"/{para}" if para and para.startswith("§") else "")


def write_csv(c, faults, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "issue", "confidence", "act", "act_title", "where", "quote", "points_to", "found",
                    "lovdata", "note"])
        for x in faults:
            ev, t = x["evidence"], x["evidence"].get("target") or {}
            to = " ".join(v for v in (t.get("act"), t.get("unit"), t.get("para"), t.get("path")) if v)
            words = SPLIT.get((x["kind"], ev.get("outcome")), PLAIN[x["kind"]])
            w.writerow([x["id"], words, x["confidence"], x["act"], c.cat.get(x["act"], {}).get("title", ""),
                        " ".join(v for v in (x["para"], x["path"]) if v), x["quote"], to, ev.get("outcome", ""),
                        lovdata_url(x["act"], x["para"]), x["note"] or ""])


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def run(folder, csv_path, corpus):
    c = Corpus(load(os.path.join(folder, "catalogue.jsonl")),
               (json.loads(l) for l in open(os.path.join(folder, "structure.jsonl"), encoding="utf-8")), corpus)
    stats = collections.Counter()
    refs = (json.loads(l) for l in open(os.path.join(folder, "refs.jsonl"), encoding="utf-8"))
    with open(os.path.join(folder, "refs.resolved.jsonl"), "w", encoding="utf-8") as f:
        for row in reference_faults(c, refs, stats):
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    faults = reference_faults.found + numbering_faults(c)
    order = {"high": 0, "medium": 1, "low": 2}
    faults.sort(key=lambda x: (order[x["confidence"]], x["kind"], x["act"], x["para"] or "", x["path"]))
    assert len({x["id"] for x in faults}) == len(faults), "two issues share an id"
    with open(os.path.join(folder, "faults.jsonl"), "w", encoding="utf-8") as f:
        for x in faults:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    write_csv(c, faults, csv_path)
    for k, v in sorted(stats.items()):
        print(f"  {k:55} {v:9,}", file=sys.stderr)
    for k, v in sorted(collections.Counter((x["confidence"], x["kind"]) for x in faults).items()):
        print(f"  issues {k[0]:5} {k[1]:30} {v:9,}", file=sys.stderr)


def selftest():
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    struct = [r for f in sorted(os.listdir(os.path.join(here, "fixtures", "expected")))
              for r in load(os.path.join(here, "fixtures", "expected", f))] + load(os.path.join(here, "tests/lean/structure.jsonl"))
    c = Corpus(load(os.path.join(here, "tests/lean/catalogue.jsonl")), struct)
    stats, bad = collections.Counter(), []
    rows = load(os.path.join(here, "tests/lean/refs.jsonl"))
    for want, got in zip(rows, reference_faults(c, rows, stats)):
        if got["outcome"] != want["outcome"] and "left out" not in want["test"]:   # Lean ignores those rows
            bad.append((want["test"], want["raw"], want["outcome"], got["outcome"]))
    assert not bad, bad
    assert unit_key("kapVI") == "kap6" == unit_key("kapvi") and unit_key("kapIV") == "kap4"
    assert unit_key("kap3A") == "kap3a" and unit_key("kapC") == "kapc" and unit_key("kapI-2") == "kapi-2"
    assert implicit("§ 3-7", {"act": "x"}, ("x", "§1", "")) and not implicit("denne lov § 3", {"act": "x"}, ("x", "§1", ""))
    assert implicit("tredje ledd", {"act": "x", "para": "§9"}, ("x", "§9", "nr-8"))
    assert targets({"act": "x", "para": "§3-1", "path": "", "range_end": {"para": "§3-5", "path": ""}})[1]["para"] == "§3-5"
    frm = ("lov/2099-12-31-1", "§1", "ledd-2/bokstav-a")
    assert c.relative("rel:forrige-ledd", "lov/2099-12-31-1", "§1", frm) == "ledd-1"
    assert c.relative("rel:dette-ledd/bokstav-a", "lov/2099-12-31-1", "§1", frm) == "ledd-2/bokstav-a"
    assert c.relative("rel:forrige-ledd", "lov/2099-12-31-1", "§1", ("lov/2099-12-31-1", "§1", "ledd-1")) is None
    assert c.where({"act": "a", "xml_id": "kapittel-1-paragraf-2-ledd-1-punkt-3-ledd-1"}) == ("a", None, "")
    # a § that names a section of §§ (a kapittel row labelled "§7") is that unit: units are not in the Lean structure
    assert c.resolve({"act": "lov/2099-12-31-1", "para": "§7", "path": ""}, frm) == (
        "ok", {"act": "lov/2099-12-31-1", "para": None, "path": "", "unit": "§7"})
    # the same words read another way (another kind, another target) keep their id
    r = {"from": {"act": "lov/2099-12-31-1", "para": "§6", "path": "ledd-1"}, "raw": "§ 4 annet ledd", "source": "text"}
    two = []
    for path in ("ledd-2", "ledd-3"):   # repealed, missing
        t = {"act": "lov/2099-12-31-1", "para": "§4", "path": path, "punktum": None}
        list(reference_faults(c, [dict(r, target=t)], collections.Counter()))
        two += reference_faults.found
    assert len(two) == 2 and two[0]["kind"] != two[1]["kind"] and two[0]["id"] == two[1]["id"], two
    print(f"selftest ok ({len(rows)} Lean test references)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        run(sys.argv[1], os.path.join(root, "results", "mechanical.csv"), os.path.join(root, "corpus"))
