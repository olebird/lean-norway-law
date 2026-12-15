"""Find references in Lovdata XML and write refs.jsonl (SCHEMA.md 6), unresolved.

Usage: python3 tools/refs_no.py [corpus-or-xml ...] [-o out/refs.jsonl]
"""
import glob
import os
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
        self.xml_id, self.para, self.unit, self.head, self.changed = xml_id, para, unit, "", ""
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

    def visit(el, para, unit, head="", changed=""):
        if el.tag == "article" and el.get("class") in ("legalArticle", "futureLegalArticle"):
            para = el.get("data-name") or para
            head = " ".join("".join(x.itertext()) for x in el.iter("span") if x.get("class") == "legalArticleTitle")
            changed = max((date_of(*d) for x in el.iter() if x.get("class") == "changesToParent"
                           for d in CHANGED.findall("".join(x.itertext()))), default="")
        if el.tag == "section":
            unit = el.get("data-name") or unit
            h = next((c for c in el if c.tag in ("h1", "h2", "h3", "h4", "h5", "h6")), None)
            mh = re.match(r"\s*(?:Til|Merknad(?:er)? til) § ?(\d+[\w-]*)", "".join(h.itertext())) if h is not None else None
            if mh:
                para = "§" + mh.group(1)  # commentary "Til § 16 …": its "andre ledd" is § 16's
        b = Block(el.get("id"), para, unit)
        b.head, b.changed = head, changed
        out.append(b)
        fill(el, b, None, para, unit, head, changed)
        b.text = b.text.strip()

    def fill(el, b, href, para, unit, head, changed):
        if el.text:
            b.add(el.text, href)
        for ch in el:
            if skipped(ch):
                pass
            elif ch.get("id") and ch.tag != "a":
                b.cut()
                visit(ch, para, unit, head, changed)
            elif ch.tag == "br":
                b.add(" ")
            else:
                inline = ch.tag in INLINE
                if not inline:
                    b.add(" ")
                fill(ch, b, ch.get("href") if ch.tag == "a" else href, para, unit, head, changed)
                if not inline:
                    b.add(" ")
            if ch.tail:
                b.add(ch.tail, href)

    visit(main, None, None)
    return [b for b in out if b.text]


def date_of(d, mon, y):
    return f"{y}-{MONTHS[mon[:3].lower()]:02d}-{int(d):02d}"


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
PKT = rf"(?:nest siste|siste|{ORD})"
I = re.I

PARA = r"\d+(?:[A-Z]|[a-z](?=-\d)| [A-Za-z](?=-\d))?(?:-\d+[A-Z]?)*(?: ?[a-hj-zæø](?![\w])|[a-zæø](?![\w]))?(?![\w]|\.\d|,\d)"
Q = [  # qualifier kind, regex; the value group is a list of items
    ("ledd", re.compile(rf"({ORD}(?:{SEP}{ORD})*) {LEDDN}(?!\w)", I)),
    ("rel", re.compile(rf"(forrige|foregående|føregåande|neste|siste|dette|same|samme) {LEDDN}(?!\w)", I)),
    ("num", re.compile(r"\((\d{1,2})\)")),
    ("nr", re.compile(rf"(?:nr\.?|nummer) ?(\d+[a-z]?(?:(?:{SEP}|-)\d+[a-z]?(?![\w]))*)(?![\w]|\.\d)", I)),
    ("bokstav", re.compile(rf"(?:bokstav|bokstavene|litra) ([a-zæøå]\)?(?:(?! til å(?![\w])){SEP}(?:[a-hj-zæøå]\)?|i\)|i(?=[.,;]|$)))*)(?![\w])", I)),
    ("punktum", re.compile(rf"({PKT}(?:{SEP}{PKT})*) (?:punktum|punktumet|setning)(?!\w)", I)),
    ("romertall", re.compile(rf"(\([ivx]{{1,4}}\)(?:{SEP}\([ivx]{{1,4}}\))*)(?![\w])")),
    ("letter", re.compile(rf"([a-hj-zæø](?:{SEP}[a-hj-zæø])*)(?![\w(])")),  # "(1) a eller b": only right after a "(N)"
]
CONT = re.compile(r", | og | eller | samt ")
UNIT_NOUN = re.compile(r" (?:dager|døgn|dagar|uker|veker|måneder|månader|år|timer|timar|prosent|kroner|kr|ganger|gonger|"
                       r"mill|millioner|milliarder|personer|meter|km|kg|tonn|%)\b", I)
MONTH = r"(januar|februar|mars|april|mai|juni|juli|august|september|oktober|november|desember|jan|feb|mar|apr|jun|jul|aug|sept?|okt|nov|des)"
CHANGED = re.compile(rf"(\d{{1,2}})\.? {MONTH}\.? (\d{{4}})", I)  # "Endret ved lov 17 april 2020 nr. 25"
DATE_RE = re.compile(rf"(lov|lova|loven|forskrift|forskrifta|forskriften|kgl\. ?res\.|kongelig resolusjon)(?: av)? (\d{{1,2}})\.? {MONTH}\.? (\d{{4}})(?: nr\.? ?(\d+))?(?!\w)", I)
SAME_RE = re.compile(r"(?:samme|same|nevnte) (lov|lova|loven|lovs|lovens|forskrift|forskrifta|forskriften|forskrifts)(?!\w)", I)
THIS_RE = re.compile(r"(?:denne|dette) (lov|loven|lova|lovs|forskrift|forskriften|forskrifta|forskrifts)(?!\w)|(loven|lova|forskriften|forskrifta) her(?!\w)", I)
GEN_RE = re.compile(r"(lovens|lovas|loven|lova|forskriftens|forskriftas|forskriften|forskrifta)(?= (?:§|kapittel|kap\.))", I)
NAME_RE = re.compile(r"(?<![\w-])((?:\w+-(?:,| og| eller) )*\w[\w-]{2,}?(?:loven|lova|lovens|lovas|forskriften|forskrifta|forskriftens|forskriftas))(?!\w)", I)
ABBR_RE = re.compile(r"(?<![\w.])([a-zæøå]{2,8})\.? (?=§)", I)
PARA_RE = re.compile(rf"(§§?) ?({PARA})")
ITEM_RE = re.compile(rf"(§§?)? ?({PARA})")
UNIT_NUM = r"(\d+(?:\.\d+)*(?-i: ?[A-Z](?![\w]))?|(?-i:[IVXL]+)(?![\w]))"
UNIT_RE = re.compile(rf"(kapittel|kapitlene|kapitla|kapitler|kap\.) ?{UNIT_NUM}", I)
UNIT_ITEM = re.compile(UNIT_NUM)
INTERNAL_RE = re.compile(r"denne (paragraf|paragrafen)(?!\w)|dette (kapittel|kapittelet|kapitlet)(?!\w)", I)
TRIGGER = re.compile(rf"§|(?<!\w)(?:kap|lov|forskrift|kgl|kongelig|denne|dette|forrige|foregående|føregåande|neste|siste|same|samme|nevnte|{ORD})", I)
STOP_ABBR = {"jf", "jfr", "jamfør", "se", "og", "i", "etter", "nr", "kap", "art", "mv", "ref", "cf", "pkt", "iht", "sml",
             "eller", "samt", "til", "av", "om", "ved", "jfm", "flg", "første", "andre", "annet"}
STOP_NAME = {"særloven", "særlova", "hovedloven", "underloven", "modelloven", "endringsloven", "endringslova",
             "endringsforskriften", "endringsforskrifta", "hovedforskriften", "rammeloven"}


TITLE = {}  # act id -> title, filled by load_titles
TITLE_START = {}  # first three words of a lower-cased title or "lov om" name -> [(title, act id)], filled by load_titles


def load_titles(path):
    """lowercased name -> set of act ids, from data/titles.jsonl."""
    import json
    names = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            TITLE[row["id"]] = row["title"]
            tl = re.sub(r" [(\[][^()\[\]]*[)\]]$", "", " ".join(row["title"].lower().split()))  # "… skipsregister [NIS-loven]"
            for n in row["names"]:
                n = re.sub(r"\s*\(.*?\)\s*", "", n).strip().lower()
                if n:
                    names.setdefault(n, set()).add(row["id"])
            for x in {tl} | {" ".join(n.lower().split()) for n in row["names"]}:  # names like "forskrift om plantehelse"
                if re.match(r"(lov|forskrift) om ", x):
                    TITLE_START.setdefault(" ".join(x.split()[:3]), []).append((x, row["id"]))
    return names


def lookup(titles, word):
    """Ids for a short title as written: tries the word, its genitive stripped, and nynorsk -lova/-forskrifta as bokmål."""
    w = word.lower()
    tries = [w]
    if re.search(r"(lovens|lovas|forskriftens|forskriftas)$", w):
        w = w[:-1]
        tries.append(w)
    tries += [re.sub(r"lova$", "loven", w), re.sub(r"forskrifta$", "forskriften", w), re.sub(r"loven$", "lova", w)]
    tries += [re.sub(r"(?<=[^aeiouyæøå])j(?=ing)", "", t) for t in tries]  # nn "innkrevjingslova"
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
        names = {"ledd": "ledd", "nummer": "nr", "bokstav": "bokstav", "boktav": "bokstav", "punkt": "punkt"}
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
    if kind == "romertall":
        return v.strip("()")
    if kind in ("ledd", "punktum"):
        return ORDS.get(v.lower(), v.lower().replace(" ", "-") if "siste" in v.lower() else v)
    return v.lower() if kind == "bokstav" else v


class Alt:
    """One target being built: path segments, punktum, and a range end (path, punktum) if 'til' was used."""

    def __init__(self, path=(), punktum=None):
        self.path, self.punktum, self.end = list(path), punktum, None

    def copy(self):
        a = Alt(self.path, self.punktum)
        a.end = self.end
        return a


def kind_word(w):
    """'lov' or 'forskrift' for an act id, a short title or a word like 'forskriften'; else None."""
    w = (w or "").lower()
    if w.startswith("lov/") or re.search(r"(lov|lova|loven|lovs|lovens|lovas)$", w):
        return "lov"
    if w.startswith("forskrift") or re.search(r"forskrift(en|a|ens|as)?$", w):
        return "forskrift"
    return None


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
        self.rows, self.last_lov, self.last_fors, self.intro, self.named = [], None, None, {}, (None, {})
        hj = root.find(".//dd[@class='basedOn']")
        self.hjemmel = [a.get("href") for a in hj.iter("a")] if hj is not None else []
        laws = {h.split("/§")[0] for h in self.hjemmel if h.startswith("lov/")}
        self.hjemmel_law = laws.pop() if len(laws) == 1 else None
        self.paras = {a.get("data-name") for a in root.iter("article") if a.get("class") in ("legalArticle", "futureLegalArticle")}
        self.paras_l = {p.lower() for p in self.paras if p}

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
        m = SAME_RE.match(t, p)
        if m:
            last = self.last_lov if kind_word(m.group(1)) == "lov" else self.last_fors
            if last:
                return m.end(), {"act": last}  # "straffeloven §§ 34 til 39 … Samme Lovs § 79"
        m = THIS_RE.match(t, p)
        if m:
            if m.group(1) and m.group(1).lower().startswith("lov") and not self.act.startswith("lov/") and self.last_lov:
                return m.end(), {"act": self.last_lov}  # "… i lov 9. juni 1978 nr. 49 … denne lov § 37"
            return m.end(), {"act": self.word_act(m.group(1) or m.group(2)), "this": True}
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
        m = re.match(r"(?:lov|forskrift) om ", t[p:p + 14], I)
        if m and not re.search(r"(?<!\w)(?:gi|gir|gis|gje|gjev|gjeve|fastsette|fastsetje|fastset|fastsetter|utferdige|ny|nye|"
                               r"egen|eiga|eigen|særskilt|særskild|nærmere|nærare|utfyllende|utfyllande) $", t[max(0, p - 30):p], I):  # "§ 6 nr. 4 i lov om krigspensjonering for hjemmestyrkepersonell og sivilpersoner"
            low = t[p:p + 300].lower()
            hits = [(tl, i) for tl, i in TITLE_START.get(" ".join(low.split()[:3]), [])
                    if low.startswith(tl) and not re.match(r"\w", low[len(tl):len(tl) + 1])]
            if hits:
                tl, i = max(hits, key=lambda x: len(x[0]))
                return p + len(tl), {"act": i}
        m = NAME_RE.match(t, p)
        if m and t[p - 1:p] == "(" and t[m.end():m.end() + 1] == ")" and \
                re.search(rf"(?:{DATE_RE.pattern}|lov om|forskrift om)[^§.;:]*\($", t[max(0, p - 200):p], I):
            m = None  # "lov 10. februar 1967 om … (forvaltningsloven)": the short title of the act just named
        if m and re.sub(r"s$", "", m.group(1).lower()) not in STOP_NAME and not re.match(r"(loven|lova|forskrift)", m.group(1), I):
            name = m.group(1)
            pw = re.search(r"(\w+) $", t[max(0, p - 25):p])
            if pw and lookup(self.titles, pw.group(1) + " " + name):
                name = pw.group(1) + " " + name  # "psykisk helsevernloven"
            mf = FOR_TIL.search(t, max(0, p - 130), p)
            if mf and mf.group(3):  # "forskrift 23. november 2016 nr. 1360 til skatteforvaltningsloven § 7-3-4"
                d, mon, y, nr = mf.group(1, 2, 3, 4)
                return m.end(), {"act": f"forskrift/{y}-{MONTHS[mon[:3].lower()]:02d}-{int(d):02d}" + (f"-{nr}" if nr else "")}
            if mf:  # "forskrift til petroleumsloven § 85"
                name = "forskrift til " + name
                ids = self.pick(lookup(self.titles, name), "forskriften")
                return m.end(), ({"act": ids} if isinstance(ids, str) else {"act": None, "name": name})
            ids = self.pick(lookup(self.titles, name), name)
            return m.end(), ({"act": ids, "byname": True} if isinstance(ids, str) else {"act": None, "name": name})
        if before_para:
            m = GEN_RE.match(t, p)
            if m:
                return m.end(), {"act": self.word_act(m.group(1)), "word": kind_word(m.group(1))}
            m = ABBR_RE.match(t, p)
            if m and m.group(1).lower() not in STOP_ABBR and m.group(1).lower() in self.titles:
                ids = self.pick(self.titles[m.group(1).lower()], m.group(1))
                return m.end(), ({"act": ids} if ids else {"act": None, "name": m.group(1)})
        return None


FOR_TIL = re.compile(rf"forskrift(?:en)?(?: (\d{{1,2}})\.? {MONTH}\.? (\d{{4}})(?: nr\.? ?(\d+))?)?"
                     r"(?: (?:til|om) (?:utfylling|gjennomføring)(?: og (?:utfylling|gjennomføring))?(?: mv\.| m\.v\.)? av| til) $", I)
LOV_OM = re.compile(r"(lov|lova|loven|forskrift|forskrifta|forskriften) om [^§;:()]{2,150}?\((\w[\w -]*?(?:loven|lova|forskriften|forskrifta))\)", I)
NEXT = re.compile(r" (?:§|kapittel |kap\. )")
TAIL = re.compile(rf"(?:(?>{SEP}|§§? ?|\d+[A-Z]?(?:-\d+[A-Z]?)*|[IVXL]+|{ORD}|leddet|ledd|punktum|bokstav(?:ene)?|nr\.?| |[a-zæøå](?![\w])))*? i ", I)


def title_words(t, p, stop):
    """End of ' om <title words> (name)' or ' av 13. august 1915' after an act mention, if a '§' or 'kapittel'
    follows them in the same sentence; else p."""
    m = re.match(rf"(?: av)? \d{{1,2}}\.? {MONTH}\.? \d{{4}}(?: nr\.? ?\d+)?(?= (?:§|kapittel |kap\. ))", t[p:], I)
    if m:
        return p + m.end()
    m = re.match(r" (?:om|til|for|vedrørende|angående|ang\.|um) ", t[p:], I)
    if not m:
        m2 = re.match(r" \([^()§]{2,60}\)(?= (?:§|kapittel |kap\. ))", t[p:])
        return p + m2.end() if m2 else p
    n = NEXT.search(t, p, min(stop + 12, p + 220))
    if not n or n.start() > stop or re.search(r"\. [A-ZÆØÅ]|[;:\n]", t[p:n.start()]) \
            or NAME_RE.search(re.sub(r"\([^()]*\)", "", t[p:n.start()])):
        return p  # no '§' in reach, or the words name another act ("til … etter tjenestepensjonsloven, gjelder §§")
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
        self.span_from, self.span_act, self.lead, self.carry, self.other, self.own_end = {}, {}, {}, (-1, None), {}, -1
        doc.last_lov = doc.last_fors = None
        if b.head and doc.named[0] != b.para:
            doc.named = (b.para, self.head_acts(b.head))  # "§ 3-2-8. … i forskrift 19. november 1999 nr. 1158 …"
        key = max((k for k in doc.intro if (b.xml_id or "").startswith(k + "-")), key=len, default=None)
        self.intros = [(-1, len(self.t), doc.intro[key])] if key else []

    def head_acts(self, h):
        """Acts named in a § heading, by kind, as d.named holds them."""
        out = {}
        for p in sorted({m.start() for rx in (TRIGGER, NAME_RE) for m in rx.finditer(h)}):
            r = self.doc.mention(h, p, False)
            if r and r[1].get("act") != "." and (r[1].get("act") or r[1].get("name")):
                o = {"act": r[1].get("act"), "name": r[1].get("name")}
                out["any"] = o
                k = kind_word(o["act"] or o["name"])
                if k:
                    out[k] = o
        return out

    def find_intros(self):
        """'følgende straffebud i straffeloven:' names the act of the bare §§ after the colon (to the sentence end),
        or of the list items below when the block ends with the colon."""
        t = self.t
        for m in re.finditer(r"følgende\b[^.:;]{0,80}? i ", t, I):
            c = t.find(":", m.end())
            r = self.doc.mention(t, m.end(), False)
            if c < 0 or re.search(r"\. [A-ZÆØÅ]", t[m.end():c]) or not r or r[1].get("act") in (None, "."):
                continue
            stop = re.compile(r"\.(?: [A-ZÆØÅ]|$)").search(t, c)
            self.intros.append((c, stop.start() if stop else len(t), r[1]))
            if t.rstrip().endswith(":") and c == len(t.rstrip()) - 1 and self.b.xml_id:
                self.doc.intro[self.b.xml_id] = r[1]

    def run(self):
        t = self.t
        self.find_intros()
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
        if (para or "").startswith("§"):
            paths = [target["path"]] + (["/".join(alt.end[0])] if alt is not None and alt.end and not end_para else [])
            tgt = self.place_act(tgt, target, span, para, end_para, paths)
        xs = d.paras_l if target["act"] == d.act else PARAS.get(target["act"])
        bok = []
        m = letter_as_bokstav(target["act"], para, xs)
        if m:
            target["para"], bok = m.group(1), [f"bokstav-{m.group(2)}"]
            target["path"] = "/".join(bok + ([target["path"]] if target["path"] else []))
        for k in ("unit", "name"):
            if tgt.get(k):
                target[k] = tgt[k]
        if end_para:
            target["range_end"] = {"para": end_para, "path": "", "punktum": None}
        elif alt is not None and alt.end:
            target["range_end"] = {"para": target["para"], "path": "/".join(bok + list(alt.end[0])), "punktum": alt.end[1]}
        if (target["act"] or "").startswith("lov/") and target["act"] != d.act:
            d.last_lov = target["act"]
        if (target["act"] or "").startswith("forskrift/") and target["act"] != d.act:
            d.last_fors = target["act"]
        if target["act"] == d.act:
            self.own_end = span[1]
        elif target["act"] or target.get("name"):
            o = {"act": target["act"], "name": target.get("name")}
            if d.named[0] != self.b.para:
                d.named = (self.b.para, {})
            d.named[1]["any"] = o
            k = kind_word(target["act"] or target.get("name"))
            if k:
                d.named[1][k] = o
            if target["para"]:
                self.other[target["para"]] = o
            if target["para"] or target.get("unit"):
                self.carry = (span[1], tgt)
        raw = re.sub(r"^(?:, | ?og | ?eller | ?samt | ?til | ?– ?)", "", self.t[span[0]:span[1]]).replace("\n", " ")
        d.rows.append({"from": {"act": d.act, "xml_id": self.b.xml_id}, "raw": raw,
                       "source": src, "href": href, "target": target, "outcome": None, "_span": span})

    def fit_paths(self, act, para, paths):
        """fits() for each non-empty path, reading "§ 4 c" as § 4 bokstav c where act has no § 4c."""
        if not act:
            return []
        m = re.fullmatch(r"(§\d+(?:-\d+)*) ?([a-zæø])", para.lower())
        xs = self.doc.paras_l if act == self.doc.act else PARAS.get(act, ())
        if m and para.lower() not in xs and m.group(1) in xs:
            para, paths = m.group(1), ["/".join([f"bokstav-{m.group(2)}"] + ([x] if x else [])) for x in paths]
        return [fits(act, para, x) for x in paths if x]

    def place_act(self, tgt, target, span, para, end_para, paths=()):
        """pick_act, then '§ 6-10' in an act numbered 1, 2, 3 (no § 6-10, no hyphenated §§) as §§ 6 to 10."""
        tgt = self.pick_act(tgt, target, span, para, end_para, paths)
        xs = PARAS.get(target["act"]) if target["act"] else None
        m = re.fullmatch(r"§(\d+)-(\d+)([a-z]?)", para.lower())
        if m and not end_para and xs and para.lower() not in xs and int(m[1]) < int(m[2]) and \
                {"§" + m[1], f"§{m[2]}{m[3]}"} <= xs and not any("-" in x for x in xs):
            target["para"], target["range_end"] = "§" + m[1], {"para": f"§{m[2]}{m[3]}", "path": "", "punktum": None}
        return tgt

    def pick_act(self, tgt, target, span, para, end_para, paths=()):
        """The act a '§ N' row means where the words leave it open; sets target['act'] and returns the act dict."""
        d, t, p = self.doc, self.t, para.lower()
        ends = [x.lower() for x in (para, end_para) if x]
        xs = PARAS.get(target["act"]) if target["act"] else None
        if tgt.get("weak") and target["act"] != d.act and xs and any(x not in xs for x in ends) and all(x in d.paras_l for x in ends):
            target["act"] = d.act  # Lovdata carried skatteloven onto a bare "§ 3-8" only this act has
            return {"act": "."}
        if tgt.get("weak") and not end_para:
            mine = self.fit_paths(d.act, para, paths)
            if target["act"] != d.act and False in self.fit_paths(target["act"], para, paths) and mine and all(mine):
                target["act"] = d.act  # "§ 29 annet ledd nr. 1 til 16" linked to the law, whose § 29 has no list
                return {"act": "."}
            if target["act"] == d.act and not tgt.get("this") and False in mine:
                for o in (d.last_fors, d.last_lov):  # "forskrift … nr. 1408 om … <a>§ 3</a> bokstav a" linked to this act
                    r = self.fit_paths(o, para, paths)
                    if o and r and all(r):
                        target["act"] = o
                        return {"act": o}
        if tgt.get("byname") and (target["act"] or "").split("/")[-1][:10] > d.act.split("/")[-1][:10]:
            for h in d.hjemmel:  # a 1997 regulation's "skatteloven §§ 19 e": the 1911 act its hjemmel cites at § 19
                ph = parse_href(h)
                if ph and ph[0] != target["act"] and ph[0] not in TITLE and ph[0][:4] == target["act"][:4] and ph[1] and re.match(re.escape(ph[1].lower()) + r"(?![\d-])", p):
                    target["act"] = ph[0]
                    return {"act": ph[0]}
            if xs is not None and self.b.changed < target["act"].split("/")[-1][:10] and (any(x not in xs and not ((m := re.fullmatch(r"(§\d+(?:-\d+)*) ?[a-zæø]", x)) and m.group(1) in xs)
                                       for x in ends) or False in self.fit_paths(target["act"], para, list(paths) or [""])):
                target["act"] = None  # a 1961 regulation's "straffelovens § 39 nr. 5", in a § not amended since 2005, means
                return {"act": None}  # the act of 1902, not in the corpus; the 2005 act has no such §: leave the act open
        if target["act"] != d.act or para == self.b.para or tgt.get("this") or \
                re.match(r" i (?:denne|dette) | ?(?:loven|lova|forskriften|forskrifta) her", t[span[1]:], I):
            return tgt
        w = tgt.get("word")
        o = None if w else self.other.get(para)  # "lov om sosiale tjenester § 4-2 bokstav b. … i § 4-2 bokstavene a, c og d"
        stem = re.match(r"§\d+[a-z]?-\d+[a-z]?(?=-)", p)  # "§ 1-6-5 c": an item of this act's § 1-6
        letter = re.fullmatch(r"(§\d+(?:-\d+)*) ?[a-zæø]", p)  # "§ 3b": § 3 bokstav b
        if o is None and d.paras_l and p not in d.paras_l and not (stem and stem.group() in d.paras_l) and \
                not (letter and letter.group(1) in d.paras_l) and d.named[0] == self.b.para and \
                not re.fullmatch(r"(?:, | og | eller | samt | til | ?– ?)", t[self.own_end:span[0]]):
            o = d.named[1].get(w or "any")  # "Følgende bestemmelser i virksomhetssikkerhetsforskriften … forskriften § 31"
        if o:
            target["act"] = o.get("act")
            return dict(o, **{k: tgt[k] for k in ("unit",) if tgt.get(k)})
        return tgt

    # ------------------------------------------------------------ qualifiers: "første ledd bokstav a annet punktum"

    def quals(self, p, alt, cur=None, kinds=None):
        t, alts, pos, got, last = self.t, [alt], p, False, None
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
                    mf = re.match(r"(?:någjeldende|nåværende) ", t[q:]) if got else None
                    q += mf.end() if mf else 0
                for kind, rx in Q:
                    if kinds and not got and kind not in kinds or kind == "letter" and last != "num":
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
            if kind == "letter":
                kind = "bokstav"
            base = alts[-1]
            if sep and kind == "romertall" and not any(kind_of(x) == kind for x in base.path):
                sep = False  # "bokstav b, (i) og (ii)": a level below, not a sibling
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
            pos, got, last = m.end(), True, kind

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
            mend, tgt, src = self.dated(p, *r)
            q = title_words(t, mend, self.next_link(mend))
            if t.startswith(" ", q) and (PARA_RE.match(t, q + 1) or UNIT_RE.match(t, q + 1)):
                if self.link_at(q + 1):
                    self.span_from[q + 1] = p  # the words before the link belong to its row
                    self.span_act[q + 1] = tgt
                    return q
                if PARA_RE.match(t, q + 1):
                    return self.para_chain(q + 1, tgt, start=p, src=src)
                return self.unit_chain(q + 1, tgt, start=p, src=src)
            r = self.doc.mention(t, p, False)
            if r:
                mend, tgt, src = self.dated(p, *r)
                self.emit((p, paren_end(t, mend)), tgt, **(src or {}))
                return paren_end(t, mend)
            return None
        if UNIT_RE.match(t, p):
            return self.unit_chain(p, None)
        for kind, rx in Q:
            if kind in ("ledd", "rel", "punktum") and rx.match(t, p):
                return self.internal(p)
        return None

    def dated(self, p, end, tgt):
        """(end, tgt, src): a date right after a title ('… (revisorloven) av 15. januar 1999 nr. 2') names the act."""
        t, src = self.t, None
        m = re.match(r" ?av ", t[end:])
        if not m or tgt.get("act") == ".":
            return end, tgt, src
        q = end + m.end()
        lk, pr = self.link_at(q), None
        if lk:
            pr = parse_href(lk[2])
            if pr and pr[1] is None and pr[4] is None:
                return lk[1], {"act": pr[0]}, {"src": "link", "href": lk[2]}
            return end, tgt, src
        md = DATE_RE.match(re.match(r"\w+", t[p:]).group() + " " + t[q:])
        if md:
            w, d, mon, y, nr = md.groups()
            k = "lov" if w.lower().startswith("lov") else "forskrift"
            act = f"{k}/{y}-{MONTHS[mon[:3].lower()]:02d}-{int(d):02d}" + (f"-{nr}" if nr else "")
            return q + md.end() - len(w) - 1, {"act": act}, src
        return end, tgt, src

    # ------------------------------------------------------------ the three shapes

    def link(self, s, e, h):
        t, parsed = self.t, parse_href(h)
        if parsed is None or t[s:e].lower() == "i":
            return e  # nynorsk "og <a>i</a> tillegg" linked as ledd i
        act, para, hpath, hpkt, unit = parsed
        A, w, n0 = {"act": act}, self.span_act.get(s), len(self.doc.rows)
        mg = GEN_RE.match(t[s:e])
        if not w and mg and act == self.doc.act and not act.startswith(kind_word(mg.group(1)) + "/"):
            w = {"act": self.doc.word_act(mg.group(1)), "word": kind_word(mg.group(1))}  # "<a>lovens § 3</a>" linked to this forskrift
        tail = self.tail_act(e) if (para or unit) and not w else None
        if tail:
            w = tail[0]
        if w and (w.get("act") != "." and (w["act"] and not act.startswith(w["act"]) or
                                            not w["act"] and act not in (lookup(self.doc.titles, w.get("name") or "") or {act}))
                  or w.get("act") == "." and w.get("this") and act != self.doc.act):  # "denne forskrift <a>§ 8</a>" linked to the law
            A = dict(w)  # "lov 17. juli 1925 nr. 11 om Svalbard <a>§ 4</a>" linked to another act: the words win
        else:
            tail = None
            if w and w.get("act") == ".":
                A.update({k: w[k] for k in ("this", "word") if w.get(k)})  # "denne forskrift <a>§ 6-13</a>"
            elif w and w.get("byname") and w.get("act") == act:
                A["byname"] = w["byname"]  # "straffelovens <a>§ 39</a> nr. 5" linked to the act the name means now
            elif not w and (mn := NAME_RE.match(t[s:e])) and self.doc.pick(lookup(self.doc.titles, mn.group(1)), mn.group(1)) == act:
                A["byname"] = True  # "<a>straffelovens § 39</a>"
        src = {"src": "link", "href": h}
        lt, s0 = t[s:e], self.span_from.get(s, s)
        if not w and re.match(r"§|\d", lt):
            A["weak"] = True  # a bare "§ 3-8": the act is Lovdata's guess
        if unit:
            m = re.match(r"(kap|del)(.*)", unit)
            if not m:
                self.emit((s0, e), dict(A, unit=unit), **src)
                return e
            mw = UNIT_RE.search(lt)
            w, hn = (mw.group(2).replace(" ", "").lower(), m.group(2).lower()) if mw else ("", "")
            num = mw.group(2) if mw and m.group(1) == "kap" and not (w.startswith(hn) or hn.startswith(w)) else m.group(2)
            unit = m.group(1) + num  # "kapittel VI" linked as kap6: the words win
            mr = re.match(r" til | ?– ?", t[e:])
            nxt = self.link_at(e + mr.end()) if mr else None
            p2 = parse_href(nxt[2]) if nxt else None
            if p2 and p2[0] == act and p2[4] and p2[4].startswith(m.group(1)):
                self.emit((s0, e + mr.end()), dict(A, unit=unit), **src)
                self.doc.rows[-1]["target"]["range_end"] = {"unit": p2[4], "para": None, "path": "", "punktum": None}
                return e + mr.end()  # the range end is a link of its own, read next
            units, pos = self.unit_items(e, [[num, None]])
            self.emit_units(units, A, (s0, pos), m.group(1), src)
            return self.take_tail(tail, pos, n0)
        if para is None:
            q = title_words(t, e, self.next_link(e))
            if t.startswith(" §", q) and PARA_RE.match(t, q + 1) and not self.link_at(q + 1):
                return self.para_chain(q + 1, A, start=s0, src=src)
            if t.startswith(" ", q) and UNIT_RE.match(t, q + 1) and not self.link_at(q + 1):
                return self.unit_chain(q + 1, A, start=s0, src=src)
            if t.startswith(" ", q) and self.link_at(q + 1) and (PARA_RE.match(t, q + 1) or UNIT_RE.match(t, q + 1)) and \
                    not NAME_RE.fullmatch(lt) and not re.search(r" (?:om|til|for|um) ", lt) and not re.search(r" (?:å|som|gjelder|gjeld|skal|kan|må|er|blir|anses|henhold|medhold|etter|jf\.)(?!\w)", t[e:q]):
                self.span_act.setdefault(q + 1, A)  # "<a>forskrift … nr. 435</a> om … <a>§ 9</a>", § linked to this act
            self.emit((s0, paren_end(t, e)), A, **src)
            return paren_end(t, e)
        if THIS_RE.fullmatch(lt) or NAME_RE.fullmatch(lt):
            self.emit((s0, e), A, **src)
            return e
        mw = re.search(rf"§§? ?({PARA})", lt)
        if mw and para.startswith("§"):
            wp = norm_para(mw.group(1))
            if not (wp.lower().startswith(para.lower()) or para.lower().startswith(wp.lower())) or \
                    len(wp) > len(para) and wp.lower() in PARAS.get(act, ()):  # "<a>§ 2a bokstav b</a>" linked to § 2
                para, hpath, hpkt = wp, [], None  # "<a>§ 4-3</a>" linked to §4-2: the words win
        m = re.search(rf"§§? ?{PARA}", lt) or re.match(PARA, lt)
        q0, end = (s + m.end() if m else s), e
        if re.search(r"\d$", lt):
            mm = re.match(r" ?([a-hj-zæø])(?![\w])|(i)(?![\w])", t[e:])
            mc = re.match(r" ?[A-Za-z]-\d+(?![\w])", t[e:])  # "<a>§ 13</a> a-4" linked to §13a-4: the href has it
            if mc and norm_para(lt[re.search(r"\d", lt).start():] + mc.group()).lower().endswith(para.lower()[1:]):
                end = e + mc.end()
                q0 = max(q0, end)
            elif mm:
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
        if s in self.lead and len(alts) == 1 and alts[0].punktum is None:
            alts = [Alt(alts[0].path, a.punktum) for a in self.lead[s]]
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
            self.emit((s0, qend), A, alt=a, para=para, end_para=endp, **src)
        if nxt and qend == nxt[0]:
            if A["act"] != act:
                self.span_act[nxt[0]] = A
            return qend  # the next link is read on its own as well
        mb = re.match(r"(?:, | og | eller )(?=\d)", t[qend:])
        if s0 != s and mb and self.link_at(qend + mb.end()):
            self.span_from[qend + mb.end()] = s0  # "denne forskrift <a>§§ 9-5</a> og <a>9-6</a>": both carry the words
            if A["act"] != act:
                self.span_act[qend + mb.end()] = A
        mc = re.match(r"(?:, | og | eller | samt )(?=§)", t[qend:])
        nl = self.link_at(qend + mc.end()) if mc else None
        if nl and A["act"] != act and parse_href(nl[2]) and parse_href(nl[2])[0] == act:
            self.span_act.setdefault(nl[0], A)  # "forskrift … nr. 1255 om … <a>§ 3</a> og <a>§ 5</a>", both linked to this act
        return self.take_tail(tail, self.more_items(qend, A, s0), n0)

    def take_tail(self, tail, end, n0):
        """When the act words after a link chain start right at `end`, they belong to the rows just emitted."""
        if not tail or end != tail[1]:
            return end
        for r in self.doc.rows[n0:]:
            if r["_span"] and r["_span"][1] == end:
                r["_span"] = (r["_span"][0], tail[2])
                r["raw"] += self.t[end:tail[2]].replace("\n", " ")
        return tail[2]

    def tail_act(self, e):
        """An act named after the items that follow a link ('<a>kapitlene 3</a>, <a>4</a> og 12 i opplæringslova'):
        (target, start of ' i ', end of the act words), or None. Only explicit acts, not 'loven' or 'denne forskrift'."""
        t = self.t
        m = TAIL.match(t, e)
        if not m:
            return None
        q = m.end()
        lk = self.link_at(q)
        if lk:
            pr = parse_href(lk[2])
            return ({"act": pr[0]}, q - 3, lk[1]) if pr and pr[1] is None and pr[4] is None else None
        if THIS_RE.match(t, q) or re.match(r"(loven|lova|forskriften|forskrifta)(?!\w)", t[q:], I):
            return None
        r = self.doc.mention(t, q, False)
        if r and r[1].get("act") != "." and (r[1].get("act") or r[1].get("name")):
            return r[1], q - 3, r[0]
        return None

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
            ms = re.match(r"(, | og | eller | samt | til | ?– ?)(?=§)", t[pos:])
            if not ms:
                break
            q = pos + ms.end()
        if not groups:
            return None
        end = groups[-1][1]
        tgts = None
        if tgt is None:
            tgt, end2, src = self.suffix_act(end, src)
            if end2 == end and tgt.get("act") == ".":
                tgt = self.context_act(groups[0][0]) or tgt
            groups[-1][1] = end = end2
        elif len(groups) > 1:
            t2, end2, src2 = self.suffix_act(end, src)
            if end2 != end:  # "forsikringsvirksomhetsloven § 12-5 og § 1 i forskriften her"
                tgts = {len(groups) - 1: (t2, src2)}
                groups[-1][1] = end = end2
        for i, (gs, ge, items_) in enumerate(groups):
            tg, sr = (tgts or {}).get(i, (tgt, src))
            for para, alts, endp in items_:
                for a in alts:
                    self.emit((gs, ge), tg, alt=a, para=para, end_para=endp, **(sr or {}))
        return end

    def context_act(self, p):
        """The act of a bare '§ N' with no act of its own: carried from the reference just before it in a list
        ('… (skatteloven) § 44, § 45'), else from a list intro ('følgende … i straffeloven:')."""
        if re.fullmatch(r"(?:, | og | eller | samt )", self.t[self.carry[0]:p]):
            return dict(self.carry[1], weak=True)
        return next((dict(a) for c, z, a in self.intros if c < p <= z), None)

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
                mp = PARA_RE.match(t, q)
                if mp and not self.hits_link(q, mp.end()):
                    items_[-1][2] = norm_para(mp.group(2))
                    return pos  # para_chain reads the end as its own reference
                q = mp.start(2) if mp else q
            mi = re.compile(PARA).match(t, q)
            if not mi or q in self.starts or self.hits_link(q, mi.end()) or UNIT_NOUN.match(t, mi.end()):
                return pos
            if rng:
                items_[-1][2] = norm_para(mi.group())
                pos = mi.end()
                continue
            alts, pos = self.quals(mi.end(), Alt())
            items_.append([norm_para(mi.group()), alts, None])

    def more_items(self, pos, tgt, start):
        """Bare items after a link: '<a>§§ 3-1</a> første ledd, 3-2 andre ledd'. They share the link's row."""
        items_ = [[None, [Alt()], None]]
        end = self.bare_items(pos, items_)
        for para, alts, endp in items_[1:]:
            for a in alts:
                self.emit((start, end), tgt, alt=a, para=para, end_para=endp)
        if items_[0][2]:  # a range end after the link: '<a>§ 3</a> til 5'
            for r in self.doc.rows[::-1]:
                if r["_span"][1] == pos:
                    r["target"]["range_end"] = {"para": items_[0][2], "path": "", "punktum": None}
                    if tgt.get("weak") and r["target"]["para"]:
                        self.place_act(tgt, r["target"], r["_span"], r["target"]["para"], items_[0][2])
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
                return {"act": self.doc.word_act(m.group(1)), "word": kind_word(m.group(1))}, q + m.end(), src
        return {"act": "."}, pos, src

    def unit_chain(self, p, tgt, start=None, src=None):
        t = self.t
        m = UNIT_RE.match(t, p)
        if re.search(r"vedlegg [\dIVXL]+[A-Za-z]? ?$", t[max(0, p - 20):p], I) or \
                re.match(r" (?:i|til) (?:del \S+ i )?vedlegg", t[m.end():], I):
            return m.end()
        if re.match(r",? post \d", t[m.end():]):
            return m.end()  # "kap. 553, post 60": a budget chapter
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

    def emit_units(self, units, tgt, span, prefix, src):
        for i, (u, z) in enumerate(units):  # only the first unit is the link's; "og 9" after it is text
            self.emit(span, dict(tgt, unit=prefix + u.replace(" ", "")), **(src or {} if i == 0 else {}))
            if z:
                self.doc.rows[-1]["target"]["range_end"] = {"unit": prefix + z.replace(" ", ""), "para": None, "path": "", "punktum": None}

    def internal(self, p):
        """'etter første ledd', 'forrige ledd', 'andre punktum', 'annet ledd i § 20' inside this paragraf."""
        t = self.t
        alts, end = self.quals(p, Alt(), kinds=("ledd", "rel", "punktum"))
        if end == p:
            return None
        if re.search(r"(?:nytt|nye|ny) $", t[max(0, p - 5):p], I) and not t.startswith(" i ", end):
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
            if lk and parse_href(lk[2]) and parse_href(lk[2])[1] and all(a.punktum is not None and not a.path for a in alts):
                self.lead[lk[0]], self.span_from[lk[0]] = alts, p  # "tredje punktum i <a>§ 13</a> første ledd"
                return q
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
        tgt, para = {"act": "."}, self.b.para
        mb = re.search(rf"§ ?({PARA}) (?:bortsett fra|unntatt|med unntak av) $", t[max(0, p - 40):p])
        prev = [r for r in self.doc.rows if r["from"]["xml_id"] == self.b.xml_id and r["_span"] and r["_span"][1] <= p]
        if mb and prev and prev[-1]["target"]["para"] == norm_para(mb.group(1)):
            tgt, para = {"act": prev[-1]["target"]["act"]}, prev[-1]["target"]["para"]  # an exception to the § just named
        for a in alts:
            if a.punktum is not None and not a.path:
                a.path = ["rel:dette-ledd"]
            self.emit((p, end), tgt, alt=a, para=para)
        return end


PARAS = {}  # act id -> its § names, lower-cased, over the whole corpus the file sits in (filled by scan_doc)
PARAS_ROOT = [None]
FILES = {}  # act id -> its XML file in that corpus
SHAPES = {}  # act id -> {§ name lower-cased: [list items in each ledd]}, read on demand
LEDD_CLASS = ("legalP", "numberedLegalP")


def shape_of(root):
    """{§ name: [number of list items in each ledd]} for one act; a § with no ledd elements counts as one ledd."""
    out = {}
    for art in root.iter("article"):
        if art.get("class") not in ("legalArticle", "futureLegalArticle"):
            continue
        ledds = []

        def walk(e, acc, stop):
            for c in e:
                if c.tag == "article" and c.get("class") in stop:
                    continue
                if c.tag == "li":
                    acc.append(c)
                elif c.tag == "article" and c.get("class") in LEDD_CLASS and acc is ledds:
                    ledds.append(c)
                else:
                    walk(c, acc, stop)

        walk(art, ledds, ("legalArticle", "futureLegalArticle", "listArticle"))
        ledds = [x for x in ledds if x.tag == "article"]
        counts = []
        for l in ledds or [art]:
            items = []
            walk(l, items, LEDD_CLASS + ("listArticle", "legalArticle", "futureLegalArticle"))
            counts.append(len(items))
        out[(art.get("data-name") or "").lower()] = counts
    return out


def fits(act, para, path):
    """Whether act's § para has the ledd and list item path names: True, False, or None if the § is unknown."""
    if not act or act not in FILES and act not in SHAPES:
        return None
    if act not in SHAPES:
        SHAPES[act] = shape_of(ET.parse(FILES[act]).getroot())
    sh = SHAPES[act].get(para.lower())
    if sh is None:
        return None
    ledd = item = None
    for seg in (path or "").split("/"):
        k, _, v = seg.partition("-")
        if k == "ledd" and v.isdigit():
            ledd = int(v)
        elif k in ("nr", "bokstav") and item is None:
            item = int(v) if v.isdigit() else ord(v[0]) - 96 if v.isalpha() and len(v) == 1 else None
    if ledd and ledd > len(sh):
        return False
    if item:
        return item <= (sh[ledd - 1] if ledd else max(sh))
    return True


def letter_as_bokstav(act, para, paras):
    """The match for "§ 3b" read as § 3 bokstav b: only where the act has § 3 but no § 3b, and § 3 has a bokstav b.

    A § the act no longer has ("§ 2-1a", renumbered) is then reported as a missing §, not as a missing bokstav."""
    m = re.fullmatch(r"(§\d+(?:-\d+)*) ?([a-zæø])", para or "")
    if not m or not paras or para.lower() in paras or m.group(1).lower() not in paras:
        return None
    return None if fits(act, m.group(1), f"bokstav-{m.group(2)}") is False else m


ART_RE = re.compile(r'class="(?:legalArticle|futureLegalArticle)" data-lovdata-URL="[A-Z]+/([a-z]+/[^/"]+)/[^"]*" data-name="([^"]+)"')


def load_paras(root):
    """Every act's § names in the corpus at root (corpus/<collection>/<kind>/<file>.xml); about half a second."""
    PARAS.clear(), FILES.clear(), SHAPES.clear()
    for f in glob.glob(os.path.join(root, "*", "*", "*.xml")):
        with open(f, encoding="utf-8") as fh:
            for a, p in ART_RE.findall(fh.read()):
                PARAS.setdefault(a, set()).add(p.lower())
                FILES.setdefault(a, f)
    PARAS_ROOT[0] = root


def scan_doc(path, titles):
    """All reference rows for one XML file, plus counts of links left out."""
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(path))))
    if PARAS_ROOT[0] != root_dir:
        load_paras(root_dir)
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
