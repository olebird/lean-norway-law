"""Find references in Lovdata XML and write refs.jsonl (SCHEMA.md 6), unresolved.

Usage: python3 tools/refs_no.py [corpus-or-xml ...] [-o out/refs.jsonl]
"""
import re
import sys
import xml.etree.ElementTree as ET

INLINE = {"a", "i", "b", "em", "strong", "span", "sup", "sub", "small", "s", "u"}
SKIP_CLASS = {"changesToParent", "footnote", "footnotes", "footnotereference", "document-change",
              "legalArticleHeader", "futureLegalArticleHeader"}
KINDS = {"nl": "lov", "sf": "forskrift", "del": "delegering", "ins": "instruks", "stv": "stortingsvedtak"}


def skipped(el):
    """Parts of the body that are not law text: headings, amendment notes, footnotes, annexes, embedded instruments."""
    if el.tag in ("h1", "h2", "h3", "h4", "h5", "h6", "header", "footer"):
        return True
    if el.get("class") in SKIP_CLASS:
        return True
    name = el.get("data-name") or ""
    return name.startswith("vedlegg") or "/" in name


class Block:
    """The text a Lovdata element with an `id` holds itself, with its links. Runs cut by an id'd child are joined by \\n."""

    def __init__(self, xml_id, para, unit):
        self.xml_id, self.para, self.unit = xml_id, para, unit
        self.text, self.links = "", []  # links: (start, end, href)

    def add(self, s, href=None):
        s = re.sub(r"\s+", " ", s)
        if not s:
            return
        if not self.text or self.text.endswith((" ", "\n")):
            s = s.lstrip(" ")
        start = len(self.text) + (len(s) - len(s.lstrip(" ")))
        self.text += s
        if href is not None:
            end = len(self.text.rstrip(" "))
            if end > start:
                self.links.append((start, end, href))

    def cut(self):
        self.text = self.text.rstrip(" ")
        if self.text and not self.text.endswith("\n"):
            self.text += "\n"


def blocks(main):
    """Yield a Block for every id'd element in <main>, in document order, skipping what `skipped` says."""
    out = []

    def visit(el, para, unit):
        if el.tag == "article" and el.get("class") in ("legalArticle", "futureLegalArticle"):
            para = el.get("data-name") or para
        if el.tag == "section":
            unit = el.get("data-name") or unit
        b = Block(el.get("id"), para, unit)
        out.append(b)
        fill(el, b, None, para, unit)
        b.text = b.text.strip()

    def fill(el, b, href, para, unit):
        if el.text:
            b.add(el.text, href)
        for ch in el:
            if skipped(ch):
                pass
            elif ch.get("id") and ch.tag != "a":
                b.cut()
                visit(ch, para, unit)
            elif ch.tag == "br":
                b.add(" ")
            else:
                inline = ch.tag in INLINE
                if not inline:
                    b.add(" ")
                fill(ch, b, ch.get("href") if ch.tag == "a" else href, para, unit)
                if not inline:
                    b.add(" ")
            if ch.tail:
                b.add(ch.tail, href)

    visit(main, None, None)
    return [b for b in out if b.text]


def load(path):
    """(act id, kind, lang, root) for one Lovdata XML file."""
    root = ET.parse(path).getroot()
    act = root.find(".//dd[@class='refid']").text.strip()
    folder, name = path.replace("\\", "/").split("/")[-2:]
    kind = KINDS.get(folder) or KINDS.get(name.split("-")[0], "?")
    return act, kind, root.get("lang") or "no", root


# ---------------------------------------------------------------- words

ORDS = {"første": 1, "fyrste": 1, "annet": 2, "andre": 2, "tredje": 3, "fjerde": 4, "femte": 5, "sjette": 6,
        "sjuende": 7, "syvende": 7, "åttende": 8, "niende": 9, "tiende": 10, "ellevte": 11, "tolvte": 12,
        "trettende": 13, "fjortende": 14, "femtende": 15, "sekstende": 16, "syttende": 17, "søttende": 17,
        "attende": 18, "nittende": 19, "tjuende": 20, "tyvende": 20}
ORD = "(?:" + "|".join(sorted(ORDS, key=len, reverse=True)) + ")"
REL = {"forrige": "forrige", "foregående": "forrige", "føregåande": "forrige", "neste": "neste", "siste": "siste",
       "dette": "dette", "same": "dette", "samme": "dette"}
MONTHS = {m: i for i, ms in enumerate(["jan", "feb", "mar", "apr", "mai", "jun", "jul", "aug", "sep", "okt", "nov", "des"], 1)
          for m in [ms]}
SEP = r"(?:, | og | eller | samt | til | ?– ?)"
LEDDN = r"(?:ledd|leddet|leden|ledet|leddene|stykke|stykket)"
I = re.I

PARA = r"\d+[A-Z]?(?:-\d+[A-Z]?)*(?: ?[a-hj-zæø](?![\w])|[a-zæø](?![\w]))?(?![\w]|\.\d|,\d)"
Q = [  # qualifier kind, regex; the value group is a list of items
    ("ledd", re.compile(rf"({ORD}(?:{SEP}{ORD})*) {LEDDN}(?!\w)", I)),
    ("rel", re.compile(rf"(forrige|foregående|føregåande|neste|siste|dette|same|samme) {LEDDN}(?!\w)", I)),
    ("num", re.compile(r"\((\d{1,2})\)")),
    ("nr", re.compile(rf"(?:nr\.?|nummer) ?(\d+[a-z]?(?:(?:{SEP}|-)\d+[a-z]?(?![\w]))*)(?![\w]|\.\d)", I)),
    ("bokstav", re.compile(rf"(?:bokstav|bokstavene|litra) ([a-zæøå]\)?(?:{SEP}(?:[a-hj-zæøå]\)?|i\)|i(?=[.,;]|$)))*)(?![\w])", I)),
    ("punktum", re.compile(rf"({ORD}(?:{SEP}{ORD})*|siste) (?:punktum|punktumet|setning)(?!\w)", I)),
]
CONT = re.compile(r", | og | eller | samt ")
UNIT_NOUN = re.compile(r" (?:dager|døgn|dagar|uker|veker|måneder|månader|år|timer|timar|prosent|kroner|kr|ganger|gonger|"
                       r"mill|millioner|milliarder|personer|meter|km|kg|tonn|%)\b", I)
MONTH = r"(januar|februar|mars|april|mai|juni|juli|august|september|oktober|november|desember|jan|feb|mar|apr|jun|jul|aug|sept?|okt|nov|des)"
DATE_RE = re.compile(rf"(lov|lova|loven|forskrift|forskrifta|forskriften|kgl\. ?res\.|kongelig resolusjon)(?: av)? (\d{{1,2}})\.? {MONTH}\.? (\d{{4}})(?: nr\.? ?(\d+))?(?!\w)", I)
THIS_RE = re.compile(r"(?:denne|dette) (lov|loven|lova|forskrift|forskriften|forskrifta)(?!\w)|(loven|lova|forskriften|forskrifta) her(?!\w)", I)
GEN_RE = re.compile(r"(lovens|lovas|loven|lova|forskriftens|forskriftas|forskriften|forskrifta)(?= (?:§|kapittel|kap\.))", I)
NAME_RE = re.compile(r"(?<![\w-])((?:\w+-(?:,| og| eller) )*\w[\w-]{2,}?(?:loven|lova|lovens|lovas|forskriften|forskrifta|forskriftens|forskriftas))(?!\w)", I)
ABBR_RE = re.compile(r"(?<![\w.])([a-zæøå]{2,8})\.? (?=§)", I)
PARA_RE = re.compile(rf"(§§?) ?({PARA})")
ITEM_RE = re.compile(rf"(§§?)? ?({PARA})")
UNIT_NUM = r"(\d+(?:\.\d+)*(?-i: ?[A-Z](?![\w]))?|(?-i:[IVXL]+)(?![\w]))"
UNIT_RE = re.compile(rf"(kapittel|kapitlene|kapitla|kapitler|kap\.) ?{UNIT_NUM}", I)
UNIT_ITEM = re.compile(UNIT_NUM)
INTERNAL_RE = re.compile(r"denne (paragraf|paragrafen)(?!\w)|dette (kapittel|kapittelet|kapitlet)(?!\w)", I)
TRIGGER = re.compile(rf"§|(?<!\w)(?:kap|lov|forskrift|kgl|kongelig|denne|dette|forrige|foregående|føregåande|neste|siste|same|samme|{ORD})", I)
STOP_ABBR = {"jf", "jfr", "jamfør", "se", "og", "i", "etter", "nr", "kap", "art", "mv", "ref", "cf", "pkt", "iht", "sml",
             "eller", "samt", "til", "av", "om", "ved", "jfm", "flg", "første", "andre", "annet"}
STOP_NAME = {"særloven", "særlova", "hovedloven", "underloven", "modelloven", "endringsloven", "endringslova",
             "endringsforskriften", "endringsforskrifta", "hovedforskriften", "rammeloven"}


TITLE = {}  # act id -> title, filled by load_titles


def load_titles(path):
    """lowercased name -> set of act ids, from data/titles.jsonl."""
    import json
    names = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            TITLE[row["id"]] = row["title"]
            for n in row["names"]:
                n = re.sub(r"\s*\(.*?\)\s*", "", n).strip().lower()
                if n:
                    names.setdefault(n, set()).add(row["id"])
    return names


def lookup(titles, word):
    """Ids for a short title as written: tries the word, its genitive stripped, and nynorsk -lova/-forskrifta as bokmål."""
    w = word.lower()
    tries = [w]
    if re.search(r"(lovens|lovas|forskriftens|forskriftas)$", w):
        w = w[:-1]
        tries.append(w)
    tries += [re.sub(r"lova$", "loven", w), re.sub(r"forskrifta$", "forskriften", w), re.sub(r"loven$", "lova", w)]
    for t in tries:
        if t in titles:
            return titles[t]
    return None


def parse_href(href):
    """(act, para, path segments, punktum, unit) of a Lovdata href, or None for links that are not to lov/forskrift."""
    from urllib.parse import unquote
    segs = unquote(href).split("#")[0].strip("/").split("/")
    if segs[0] not in ("lov", "forskrift") or len(segs) < 2:
        return None
    act, rest = "/".join(segs[:2]), segs[2:]
    para, path, punktum, unit = None, [], None, None
    if rest and rest[0].startswith("§"):
        para, rest = rest[0], rest[1:]
        names = {"ledd": "ledd", "nummer": "nr", "bokstav": "bokstav", "punkt": "punkt"}
        for k, v in zip(rest[::2], rest[1::2]):
            if k == "setning":
                punktum = int(v) if v.isdigit() else v
            else:
                path.append(f"{names.get(k, k)}-{v}")
    elif rest and re.match(r"(kap|del|vedlegg)", rest[0]):
        unit = rest[0]
    elif rest:
        para = "/".join(rest)  # embedded instrument article, e.g. gdpr/a5
    return act, para, path, punktum, unit


def items(s):
    """'første og annet' -> [(1, None), (2, None)]; 'første til tredje' -> [(1, 3)]. Values are the raw words."""
    parts = re.split(r"(, | og | eller | samt | til | ?– ?|(?<=\d)-(?=\d))", s)
    out = [[parts[0].strip(" )"), None]]
    for sep, v in zip(parts[1::2], parts[2::2]):
        v = v.strip(" )")
        if sep.strip() in ("til", "–", "-"):
            out[-1][1] = v
        else:
            out.append([v, None])
    return out


def seg(kind, v):
    if kind in ("ledd", "punktum"):
        return ORDS.get(v.lower(), "siste" if v.lower() == "siste" else v)
    return v.lower() if kind == "bokstav" else v


class Alt:
    """One target being built: path segments, punktum, and a range end (path, punktum) if 'til' was used."""

    def __init__(self, path=(), punktum=None):
        self.path, self.punktum, self.end = list(path), punktum, None

    def copy(self):
        a = Alt(self.path, self.punktum)
        a.end = self.end
        return a


def kind_of(s):
    return "ledd" if s.startswith("rel:") else s.split("-")[0]


def apply(alt, kind, value):
    """New alts from one qualifier match applied to `alt`."""
    out = []
    if kind == "rel":
        a = alt.copy()
        a.path.append(f"rel:{REL[value.lower()]}-ledd")
        return [a]
    if kind == "num":
        a = alt.copy()
        a.path.append(f"ledd-{value}")
        return [a]
    for v, end in items(value):
        a = alt.copy()
        if kind == "punktum":
            a.punktum = seg(kind, v)
            if end:
                a.end = (a.path, seg(kind, end))
        else:
            a.path.append(f"{kind}-{seg(kind, v)}")
            if end:
                a.end = (a.path[:-1] + [f"{kind}-{seg(kind, end)}"], None)
        out.append(a)
    return out


class Doc:
    """One document: its act, kind and hjemmel laws, and the refs found in it."""

    def __init__(self, act, kind, lang, root, titles):
        self.act, self.kind, self.lang, self.root, self.titles = act, kind, lang, root, titles
        self.rows = []
        hj = root.find(".//dd[@class='basedOn']")
        self.hjemmel = [a.get("href") for a in hj.iter("a")] if hj is not None else []
        laws = {h.split("/§")[0] for h in self.hjemmel if h.startswith("lov/")}
        self.hjemmel_law = laws.pop() if len(laws) == 1 else None

    # ------------------------------------------------------------ acts named in the text

    def pick(self, ids, name):
        """The one act a short title names, or None. A '-loven' name prefers laws, a '-forskriften' name forskrifter
        (titles.jsonl also gives the name to delegations and amending acts whose titles mention it)."""
        if not ids:
            return None
        if len(ids) > 1:
            k = "lov/" if re.search(r"(lov|lova|loven|lovens|lovas)$", name, I) else "forskrift/"
            ids = {i for i in ids if i.startswith(k)} or ids
            if len(ids) > 1 and k == "lov/":
                ids = {i for i in ids if not TITLE.get(i, "").lower().startswith("lov om endring")} or ids
        return next(iter(ids)) if len(ids) == 1 else None

    def word_act(self, word):
        """Act meant by 'loven', 'forskriften' and the like: this document if the kind fits, else unknown."""
        w = word.lower()
        if w.startswith("lov"):
            return "." if self.act.startswith("lov/") else self.hjemmel_law
        return "." if self.act.startswith("forskrift/") else None

    def mention(self, t, p, before_para):
        """An act named at p: (end, target-dict) or None. before_para: only forms that need a '§' after them."""
        m = THIS_RE.match(t, p)
        if m:
            return m.end(), {"act": self.word_act(m.group(1) or m.group(2))}
        m = DATE_RE.match(t, p)
        if m:
            w, d, mon, y, nr = m.groups()
            k = "lov" if w.lower().startswith("lov") else "forskrift"
            act = f"{k}/{y}-{MONTHS[mon[:3].lower()]:02d}-{int(d):02d}" + (f"-{nr}" if nr else "")
            return m.end(), {"act": act}
        m = LOV_OM.match(t, p)
        if m:
            ids = self.pick(lookup(self.titles, m.group(2)), m.group(2))
            return m.end() + 1, ({"act": ids} if isinstance(ids, str) else {"act": None, "name": m.group(2)})
        m = NAME_RE.match(t, p)
        if m and t[p - 1:p] == "(" and t[m.end():m.end() + 1] == ")" and \
                re.search(rf"(?:{DATE_RE.pattern}|lov om|forskrift om)[^§.;:]*\($", t[max(0, p - 200):p], I):
            m = None  # "lov 10. februar 1967 om … (forvaltningsloven)": the short title of the act just named
        if m and re.sub(r"s$", "", m.group(1).lower()) not in STOP_NAME and not re.match(r"(loven|lova|forskrift)", m.group(1), I):
            name = m.group(1)
            pw = re.search(r"(\w+) $", t[max(0, p - 25):p])
            if pw and lookup(self.titles, pw.group(1) + " " + name):
                name = pw.group(1) + " " + name  # "psykisk helsevernloven"
            ids = self.pick(lookup(self.titles, name), name)
            return m.end(), ({"act": ids} if isinstance(ids, str) else {"act": None, "name": name})
        if before_para:
            m = GEN_RE.match(t, p)
            if m:
                return m.end(), {"act": self.word_act(m.group(1))}
            m = ABBR_RE.match(t, p)
            if m and m.group(1).lower() not in STOP_ABBR and m.group(1).lower() in self.titles:
                ids = self.pick(self.titles[m.group(1).lower()], m.group(1))
                return m.end(), ({"act": ids} if ids else {"act": None, "name": m.group(1)})
        return None


LOV_OM = re.compile(r"(lov|lova|loven|forskrift|forskrifta|forskriften) om [^§;:()]{2,150}?\((\w[\w -]*?(?:loven|lova|forskriften|forskrifta))\)", I)
NEXT = re.compile(r" (?:§|kapittel |kap\. )")


def title_words(t, p, stop):
    """End of ' om <title words> (name)' or ' av 13. august 1915' after an act mention, if a '§' or 'kapittel'
    follows them in the same sentence; else p."""
    m = re.match(rf" av \d{{1,2}}\.? {MONTH}\.? \d{{4}}(?: nr\.? ?\d+)?(?= (?:§|kapittel |kap\. ))", t[p:], I)
    if m:
        return p + m.end()
    m = re.match(r" (?:om|til|for|vedrørende|angående|ang\.|um) ", t[p:], I)
    if not m:
        m2 = re.match(r" \([^()§]{2,60}\)(?= (?:§|kapittel |kap\. ))", t[p:])
        return p + m2.end() if m2 else p
    n = NEXT.search(t, p, min(stop, p + 220))
    if not n or re.search(r"\. [A-ZÆØÅ]|[;:\n]", t[p:n.start()]):
        return p
    return n.start()


def paren_end(t, p):
    """End of ' om <title words> (xloven)' after an act mention, so the short title is part of the same reference."""
    m = re.match(r" (?:om|til|for|um) [^§;:()]{2,150}?\([^()§]{2,60}\)| \([^()§]{2,60}\)", t[p:], I)
    return p + m.end() if m and not re.search(r"\. [A-ZÆØÅ]", m.group()) else p


SEPS = re.compile(r"(, | og | eller | samt | til | ?– ?)")


def norm_para(s):
    return "§" + re.sub(r"\s", "", s)


class Scan:
    """Finds the references in one Block of a Doc."""

    def __init__(self, doc, b):
        self.doc, self.b, self.t = doc, b, b.text
        self.links = sorted(b.links)
        self.starts = {s: (s, e, h) for s, e, h in self.links}
        self.span_from = {}

    def run(self):
        t = self.t
        pos = set(self.starts)
        for rx in (TRIGGER, NAME_RE, ABBR_RE):
            pos |= {m.start() for m in rx.finditer(t)}
        done = 0
        for p in sorted(pos):
            if p < done or (p not in self.starts and self.inside_link(p)):
                continue
            end = self.at(p)
            if end:
                done = end

    # ------------------------------------------------------------ helpers

    def inside_link(self, p):
        return any(s <= p < e for s, e, _ in self.links)

    def hits_link(self, a, z, cur=None):
        """True if [a, z) overlaps a link other than `cur`."""
        return any(s < z and a < e for s, e, h in self.links if (s, e, h) != cur)

    def link_at(self, p):
        return self.starts.get(p)

    def next_link(self, p):
        return min((s for s in self.starts if s >= p), default=len(self.t))

    def emit(self, span, tgt, src="text", href=None, alt=None, para=None, end_para=None):
        d = self.doc
        act = tgt.get("act")
        target = {"act": d.act if act == "." else act, "para": para, "path": "", "punktum": None}
        if alt is not None:
            target["path"], target["punktum"] = "/".join(alt.path), alt.punktum
        for k in ("unit", "name"):
            if tgt.get(k):
                target[k] = tgt[k]
        if end_para:
            target["range_end"] = {"para": end_para, "path": "", "punktum": None}
        elif alt is not None and alt.end:
            target["range_end"] = {"para": para, "path": "/".join(alt.end[0]), "punktum": alt.end[1]}
        raw = re.sub(r"^(?:, | ?og | ?eller | ?samt | ?til | ?– ?)", "", self.t[span[0]:span[1]]).replace("\n", " ")
        d.rows.append({"from": {"act": d.act, "xml_id": self.b.xml_id}, "raw": raw,
                       "source": src, "href": href, "target": target, "outcome": None, "_span": span})

    # ------------------------------------------------------------ qualifiers: "første ledd bokstav a annet punktum"

    def quals(self, p, alt, cur=None, kinds=None):
        t, alts, pos, got = self.t, [alt], p, False
        while True:
            hit = None
            for sep in (False, True):
                if sep and not got:
                    break
                q = pos
                if sep:
                    ms = CONT.match(t, pos)
                    if not ms:
                        break
                    q = ms.end()
                elif t.startswith(" ", q):
                    q += 1
                for kind, rx in Q:
                    if kinds and not got and kind not in kinds:
                        continue
                    m = rx.match(t, q)
                    if m and not self.hits_link(q, m.end(), cur):
                        hit = (sep, kind, m)
                        break
                if hit:
                    break
            if not hit:
                return alts, pos
            sep, kind, m = hit
            base = alts[-1]
            if sep:
                k = "ledd" if kind in ("rel", "num") else kind
                if k == "punktum":
                    base = Alt(base.path)
                else:
                    i = next((i for i, s in enumerate(base.path) if kind_of(s) == k), None)
                    base = Alt(base.path[:i] if i is not None else base.path)
                alts += apply(base, kind, m.group(1))
            else:
                alts[-1:] = apply(base, kind, m.group(1))
            pos, got = m.end(), True

    # ------------------------------------------------------------ dispatch

    def at(self, p):
        t = self.t
        if p in self.starts:
            return self.link(*self.starts[p])
        if t.startswith("§", p):
            return self.para_chain(p, None)
        m = INTERNAL_RE.match(t, p)
        if m:
            if m.group(1):
                self.emit((p, m.end()), {"act": "."}, para=self.b.para)
            else:
                self.emit((p, m.end()), {"act": ".", "unit": self.b.unit})
            return m.end()
        r = self.doc.mention(t, p, True)
        if r:
            mend, tgt = r
            q = title_words(t, mend, self.next_link(mend))
            if t.startswith(" ", q) and (PARA_RE.match(t, q + 1) or UNIT_RE.match(t, q + 1)):
                if self.link_at(q + 1):
                    self.span_from[q + 1] = p  # the link names the act itself; the words before belong to it
                    return q
                if PARA_RE.match(t, q + 1):
                    return self.para_chain(q + 1, tgt, start=p)
                return self.unit_chain(q + 1, tgt, start=p)
            r = self.doc.mention(t, p, False)
            if r:
                self.emit((p, paren_end(t, r[0])), r[1])
                return paren_end(t, r[0])
            return None
        if UNIT_RE.match(t, p):
            return self.unit_chain(p, None)
        for kind, rx in Q:
            if kind in ("ledd", "rel", "punktum") and rx.match(t, p):
                return self.internal(p)
        return None

    # ------------------------------------------------------------ the three shapes

    def link(self, s, e, h):
        t, parsed = self.t, parse_href(h)
        if parsed is None:
            return e
        act, para, hpath, hpkt, unit = parsed
        src = {"src": "link", "href": h}
        lt, s0 = t[s:e], self.span_from.get(s, s)
        if unit:
            m = re.match(r"(kap|del)(.*)", unit)
            if not m:
                self.emit((s, e), {"act": act, "unit": unit}, **src)
                return e
            mr = re.match(r" til | ?– ?", t[e:])
            nxt = self.link_at(e + mr.end()) if mr else None
            p2 = parse_href(nxt[2]) if nxt else None
            if p2 and p2[0] == act and p2[4] and p2[4].startswith(m.group(1)):
                self.emit((s, e + mr.end()), {"act": act, "unit": unit}, **src)
                self.doc.rows[-1]["target"]["range_end"] = {"unit": p2[4], "para": None, "path": "", "punktum": None}
                return e + mr.end()  # the range end is a link of its own, read next
            units, pos = self.unit_items(e, [[m.group(2), None]])
            self.emit_units(units, {"act": act}, (s, e), m.group(1), src, first_only_span=pos)
            return pos
        if para is None:
            q = title_words(t, e, self.next_link(e))
            if t.startswith(" §", q) and PARA_RE.match(t, q + 1) and not self.link_at(q + 1):
                return self.para_chain(q + 1, {"act": act}, start=s0, src=src)
            if t.startswith(" ", q) and UNIT_RE.match(t, q + 1) and not self.link_at(q + 1):
                return self.unit_chain(q + 1, {"act": act}, start=s0, src=src)
            self.emit((s0, paren_end(t, e)), {"act": act}, **src)
            return paren_end(t, e)
        m = re.search(rf"§§? ?{PARA}", lt) or re.match(PARA, lt)
        q0, end = (s + m.end() if m else s), e
        if re.search(r"\d$", lt):
            mm = re.match(r" ?([a-hj-zæø])(?![\w])|(i)(?![\w])", t[e:])
            if mm:
                para, end = para + (mm.group(1) or mm.group(2)), e + mm.end()
                q0 = max(q0, end)
        alts, qend = self.quals(q0, Alt(), cur=(s, e, h))
        qend = max(qend, end)
        if hpath or hpkt is not None:
            if len(alts) == 1:
                a = alts[0]
                if a.path[:len(hpath)] != hpath:
                    a.path = list(hpath)  # the href is narrower than, or disagrees with, the words: trust the href
                if a.punktum is None:
                    a.punktum = hpkt
        endp = None
        mr = re.match(r" til | ?– ?", t[qend:])
        nxt = self.link_at(qend + mr.end()) if mr else None
        if nxt and len(alts) == 1 and parse_href(nxt[2]) and parse_href(nxt[2])[0] == act and parse_href(nxt[2])[1]:
            _, p2, hp2, pk2, _ = parse_href(nxt[2])
            if p2 != para:
                endp = p2
            elif hp2 != alts[0].path or pk2 != alts[0].punktum:
                alts[0].end = (hp2, pk2)
            qend += mr.end()
        for a in alts:
            self.emit((s0, qend), {"act": act}, alt=a, para=para, end_para=endp, **src)
        if nxt and qend == nxt[0]:
            return qend  # the next link is read on its own as well
        mb = re.match(r"(?:, | og | eller )(?=\d)", t[qend:])
        if s0 != s and mb and self.link_at(qend + mb.end()):
            self.span_from[qend + mb.end()] = s0  # "denne forskrift <a>§§ 9-5</a> og <a>9-6</a>": both carry the words
        return self.more_items(qend, {"act": act})

    def para_chain(self, p, tgt, start=None, src=None):
        """'§ 3 første ledd, 4 og 6 i loven' and following '§ N' groups; tgt is the act named before, if any."""
        t, groups, q = self.t, [], p
        while True:
            m = PARA_RE.match(t, q)
            if not m or self.hits_link(q, m.end()):
                break
            marker, items_ = m.group(1), []
            alts, pos = self.quals(m.end(), Alt())
            items_.append([norm_para(m.group(2)), alts, None])
            pos = self.bare_items(pos, items_)
            it = items_[0]
            if marker == "§§" and len(items_) == 1 and len(it[1]) > 1 and it[1][-1].path and it[1][-1].path[-1].startswith("nr-") \
                    and re.search(rf" og \d+$", t[m.end():pos]):
                last = it[1].pop()
                items_.append([norm_para(last.path[-1][3:]), [Alt()], None])
            if marker == "§§" and len(items_) == 1 and it[2] is None and it[1][0].path == [] and it[1][0].punktum is None \
                    and len(it[1]) == 1 and re.fullmatch(r"§\d+-\d+", it[0]):
                a, z = it[0][1:].split("-")
                it[0], it[2] = "§" + a, "§" + z
            groups.append([start if start is not None and not groups else q, pos, items_])
            ms = re.match(r"(, | og | eller | samt )(?=§)", t[pos:])
            if not ms:
                break
            q = pos + ms.end()
        if not groups:
            return None
        end = groups[-1][1]
        if tgt is None:
            tgt, end, src = self.suffix_act(end, src)
            groups[-1][1] = end
        for gs, ge, items_ in groups:
            for para, alts, endp in items_:
                for a in alts:
                    self.emit((gs, ge), tgt, alt=a, para=para, end_para=endp, **(src or {}))
        return end

    def bare_items(self, pos, items_):
        """Items after the first without their own '§': ', 4 og 6', ' til 3-5', ' – § 25'."""
        t = self.t
        while True:
            ms = SEPS.match(t, pos)
            if not ms:
                return pos
            rng = ms.group().strip() in ("til", "–")
            q = ms.end()
            if rng and t.startswith("§", q):
                q = PARA_RE.match(t, q).start(2) if PARA_RE.match(t, q) else q
            mi = re.compile(PARA).match(t, q)
            if not mi or q in self.starts or self.hits_link(q, mi.end()) or UNIT_NOUN.match(t, mi.end()):
                return pos
            if rng:
                items_[-1][2] = norm_para(mi.group())
                pos = mi.end()
                continue
            alts, pos = self.quals(mi.end(), Alt())
            items_.append([norm_para(mi.group()), alts, None])

    def more_items(self, pos, tgt):
        """Bare items after a link: '<a>§§ 3-1</a> første ledd, 3-2 andre ledd'."""
        items_ = [[None, [Alt()], None]]
        end = self.bare_items(pos, items_)
        for para, alts, endp in items_[1:]:
            for a in alts:
                self.emit((pos, end), tgt, alt=a, para=para, end_para=endp)
        if items_[0][2]:  # a range end after the link: '<a>§ 3</a> til 5'
            for r in self.doc.rows[::-1]:
                if r["_span"][1] == pos:
                    r["target"]["range_end"] = {"para": items_[0][2], "path": "", "punktum": None}
                    break
        return end

    def suffix_act(self, pos, src):
        """' i loven', ' i forvaltningsloven', ' i lov 10. februar 1967', ' i <a>act</a>' after a reference."""
        t = self.t
        if t.startswith(" i ", pos):
            q = pos + 3
            lk = self.link_at(q)
            if lk:
                parsed = parse_href(lk[2])
                if parsed and parsed[1] is None and parsed[4] is None:
                    return {"act": parsed[0]}, lk[1], {"src": "link", "href": lk[2]}
                return {"act": "."}, pos, src
            r = self.doc.mention(t, q, False)
            if r:
                return r[1], r[0], src
            m = re.match(r"(loven|lova|forskriften|forskrifta)(?!\w)", t[q:], I)
            if m:
                return {"act": self.doc.word_act(m.group(1))}, q + m.end(), src
        return {"act": "."}, pos, src

    def unit_chain(self, p, tgt, start=None, src=None):
        t = self.t
        m = UNIT_RE.match(t, p)
        if re.search(r"vedlegg [\dIVXL]+[A-Za-z]? ?$", t[max(0, p - 20):p], I) or \
                re.match(r" (?:i|til) (?:del \S+ i )?vedlegg", t[m.end():], I):
            return m.end()
        if tgt is None and re.search(r"(?:\b[A-ZÆØÅ]{2,}[\w/-]*|\w+(?<!lov)(?<!forskrift)(?:ens|ets|as)) $", t[max(0, p - 30):p]):
            return m.end()  # "SOLAS kapittel III", "forordningens kapittel 2": a chapter of something else
        units, pos = self.unit_items(m.end(), [[m.group(2), None]])
        if tgt is None:
            tgt, pos, src = self.suffix_act(pos, None)
        self.emit_units(units, tgt, (start if start is not None else p, pos), "kap", src)
        return pos

    def unit_items(self, pos, units):
        """', 6 og 7', ' til 16' after a chapter number."""
        t = self.t
        while True:
            ms = SEPS.match(t, pos)
            mi = UNIT_ITEM.match(t, ms.end()) if ms else None
            if not mi or ms.end() in self.starts or self.hits_link(ms.end(), mi.end()) or UNIT_NOUN.match(t, mi.end()):
                return units, pos
            if ms.group().strip() in ("til", "–"):
                units[-1][1] = mi.group()
            else:
                units.append([mi.group(), None])
            pos = mi.end()

    def emit_units(self, units, tgt, span, prefix, src, first_only_span=None):
        for i, (u, z) in enumerate(units):
            sp = span if i == 0 or first_only_span is None else (span[1], first_only_span)
            self.emit(sp, dict(tgt, unit=prefix + u.replace(" ", "")), **(src if i == 0 or first_only_span is None else {}) if src else {})
            if z:
                self.doc.rows[-1]["target"]["range_end"] = {"unit": prefix + z.replace(" ", ""), "para": None, "path": "", "punktum": None}

    def internal(self, p):
        """'etter første ledd', 'forrige ledd', 'andre punktum', 'annet ledd i § 20' inside this paragraf."""
        t = self.t
        alts, end = self.quals(p, Alt(), kinds=("ledd", "rel", "punktum"))
        if end == p:
            return None
        if re.search(r"(?:nytt|nye|ny) $", t[max(0, p - 5):p], I):
            return end  # "nytt tredje punktum": an amendment adds it, nothing is cited
        if t.startswith(" i ", end):
            q = end + 3
            lk = self.link_at(q)
            if lk and parse_href(lk[2]) and parse_href(lk[2])[1] and not parse_href(lk[2])[2] \
                    and self.quals(lk[1], Alt(), cur=lk)[1] == lk[1] and not re.search(r"\d ?(ledd|punktum|nr|bokstav)", t[lk[0]:lk[1]]):
                act, para = parse_href(lk[2])[:2]
                for a in alts:
                    self.emit((p, lk[1]), {"act": act}, alt=a, para=para, src="link", href=lk[2])
                return lk[1]
            m = PARA_RE.match(t, q)
            if m and not lk:
                n = len(self.doc.rows)
                stop = self.para_chain(q, None)
                new = self.doc.rows[n:]
                if len(new) == 1 and not new[0]["target"]["path"]:
                    r = self.doc.rows.pop()
                    for a in alts:
                        self.emit((p, stop), {"act": r["target"]["act"]}, alt=a, para=r["target"]["para"], src=r["source"], href=r["href"])
                        self.doc.rows[-1]["target"].update({k: v for k, v in r["target"].items() if k in ("name",)})
                return stop
        for a in alts:
            if a.punktum is not None and not a.path:
                a.path = ["rel:dette-ledd"]
            self.emit((p, end), {"act": "."}, alt=a, para=self.b.para)
        return end


def scan_doc(path, titles):
    """All reference rows for one XML file, plus counts of links left out."""
    act, kind, lang, root = load(path)
    doc = Doc(act, kind, lang, root, titles)
    misc = root.find(".//dd[@class='miscInformation']")
    shown = {}
    for a in (misc.iter("a") if misc is not None else []):
        shown.setdefault(a.get("href"), " ".join("".join(a.itertext()).split()))
    for h in doc.hjemmel:
        parsed = parse_href(h)
        tgt = {"act": h, "para": None, "path": "", "punktum": None}
        if parsed:
            a, para, hp, pk, unit = parsed
            tgt = {"act": a, "para": para, "path": "/".join(hp), "punktum": pk}
            if unit:
                tgt["unit"] = unit
        doc.rows.append({"from": {"act": act, "xml_id": None}, "raw": shown.get(h) or h, "source": "hjemmel", "href": h,
                         "target": tgt, "outcome": None, "_span": None})
    links_other = 0
    for b in blocks(root.find(".//main")):
        Scan(doc, b).run()
        links_other += sum(1 for *_, h in b.links if parse_href(h) is None)
    return doc, links_other


def main(argv):
    import collections
    import glob
    import json
    import os
    out = "out/refs.jsonl"
    if "-o" in argv:
        i = argv.index("-o")
        out = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    here = os.path.dirname(os.path.abspath(__file__))
    titles = load_titles(os.path.join(here, "..", "data", "titles.jsonl"))
    files = []
    for a in argv or [os.path.join(here, "..", "corpus")]:
        files += [a] if a.endswith(".xml") else sorted(glob.glob(f"{a}/**/*.xml", recursive=True))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    c = collections.Counter()
    with open(out, "w", encoding="utf-8") as fh:
        for f in files:
            doc, other = scan_doc(f, titles)
            c["docs"] += 1
            c["links.other"] += other
            for r in doc.rows:
                c[f"source.{r['source']}"] += 1
                tg = r["target"]
                kind = "unit" if tg.get("unit") else "para" if tg["para"] else "act"
                c[f"{r['source']}.{kind}"] += 1
                c["act.unknown"] += tg["act"] is None
                del r["_span"]
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    body = c["source.link"] + c["source.text"]
    print(f"{len(files)} files -> {out}", file=sys.stderr)
    for k in sorted(c):
        print(f"  {k:24} {c[k]:>9,}", file=sys.stderr)
    if body:
        print(f"  unlinked share (text / (link + text)) {c['source.text'] / body:.1%}", file=sys.stderr)
    return c


if __name__ == "__main__":
    main(sys.argv[1:])
