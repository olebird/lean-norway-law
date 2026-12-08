"""Turn Lovdata XML into catalogue.jsonl and structure.jsonl (SCHEMA.md 4 and 5).

  python3 tools/parse_lovdata.py /path/to/corpus           # gjeldende-*/<folder>/*.xml
  python3 tools/parse_lovdata.py fixtures/xml --out out    # a folder of loose files

Writes <out>/catalogue.jsonl and <out>/structure.jsonl, and prints what it left out, counted by element class, to
stderr. Every file is valid XML, so the standard library's ElementTree reads it.
"""
import collections, glob, html, json, os, re, sys
import xml.etree.ElementTree as ET

KIND = {"nl": "lov", "sf": "forskrift", "del": "delegering", "ins": "instruks", "stv": "stortingsvedtak"}
LIST_KIND = {"a": "bokstav", "A": "bokstav", "1": "nr", "i": "romertall", "I": "romertall"}  # SCHEMA 2: type decides
REPEALED = re.compile(r"\((Opphevet|Oppheva)\b[^()]*\)\.?$")  # SCHEMA 3, on a paragraf title or unit heading
ELIDED = "– – –"
HEADS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BLOCK = HEADS | {"br", "p", "div", "td", "th", "tr", "li", "table", "figure", "blockquote", "article"}
NOTES = {"footnotereference", "footnotes", "changesToParent"}  # never part of a node's words
HEADER = {"legalArticleHeader", "futureLegalArticleHeader"}
ARTICLE = {"legalArticle", "futureLegalArticle"}
# SCHEMA 4: the integration owner's list of acts that drop repealed paragrafs; never inferred
DROPS_REPEALED = {json.loads(l)["act"] for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                                                     "data", "drops_repealed.jsonl"), encoding="utf-8") if l.strip()}


def cls(e):
    return e.get("class") or e.tag


def norm(s):  # SCHEMA "Text normalisation"; unescape again for Lovdata's double-escaped "&amp;Delta;"
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip() or None


def words(e, top=True):
    """e's own words: its child nodes, lists and leddfortsettelse are left out at the top level, notes everywhere."""
    out = [e.text or ""]
    for c in e:
        k = cls(c)
        if not (k in NOTES or top and (c.tag in ("ol", "ul") or k in ("legalP", "leddfortsettelse"))):
            sep = " " if c.tag in BLOCK else ""
            out += [sep, words(c, False), sep]
        out.append(c.tail or "")
    return "".join(out)


def label_of(s):  # "a." → "a", "(2)" → "2", "«3." → "3", "1.2.1." → "1.2.1"
    return re.sub(r"^[\s.(«\[]+|[\s.):\]]+$", "", s or "") or None


class Doc:
    def __init__(self, root, file, rel, left_out):
        self.left_out = left_out
        head = {dd.get("class"): dd for dd in root.find(".//header/dl").findall("dd")}
        txt = lambda k: norm(words(head[k], False)) if k in head else None
        self.act = txt("refid")
        if file.endswith("-nn.xml"):  # SCHEMA 1: Grunnloven nynorsk shares its refid with the bokmål text
            self.act += "-nn"
        folder = os.path.basename(os.path.dirname(file))
        when = txt("dateInForce")
        future = bool(when and re.fullmatch(r"[^\d,]+ bestemmer", when))  # "Kongen bestemmer" with no date
        title, short = txt("title") or "", txt("titleShort") or ""
        names = [n for n in re.split(r"\s+[–-]\s+", short) if n]  # same rule as tools/build_titles.py
        m = re.search(r"\(([^()]+)\)\s*$", title)
        if m and len(m.group(1).split()) <= 3:
            names.append(m.group(1))
        changes = [a.get("href") for a in head["changesToDocuments"].iter("a")] if "changesToDocuments" in head else []
        self.catalogue = {
            "id": self.act,
            "kind": KIND.get(folder) or KIND[os.path.basename(file).split("-")[0]],
            "lang": (re.match(r"[a-z]*", root.get("lang") or "").group() or None),
            "title": title,
            "names": sorted({n.lower().rstrip(".") for n in names}),
            "status": "future" if future else "inForce",
            "date_in_force": when,  # a single date, or kept as written (SCHEMA 4)
            "ministry": [norm(words(li, False)) for li in head["ministry"].iter("li")] if "ministry" in head else [],
            "hjemmel": [a.get("href") for a in head["basedOn"].iter("a")] if "basedOn" in head else [],
            "drops_repealed": self.act in DROPS_REPEALED,
            # ponytail: title heuristic; a structural test (no legalArticle of its own) if this misfires
            "amending": bool(re.match(r"(Lov|Forskrift)\w* om (\w+ )?endring", title)),
            "file": rel,
        }
        self.status = self.catalogue["status"]
        self.amends = changes[0] if len(changes) == 1 else None
        self.rows, self.units, self.para, self.ul = [], [], None, collections.Counter()
        self.walk(root.find(".//main"), self.amends)

    def row(self, kind, path, label, status, el, title=None, text=None, tail=None, unit=None):
        r = {"act": self.act, "unit": unit, "para": self.para, "path": path, "kind": kind, "label": label,
             "status": status, "title": title, "text": text, "tail": tail, "xml_id": el.get("id")}
        self.rows.append(r)
        return r

    def skip(self, where, e, n=1):
        self.left_out[f"{where} > {e.tag}.{cls(e)}" if e.get("class") else f"{where} > {e.tag}"] += n

    # --- outside paragrafs ---------------------------------------------------------------------------------------
    def walk(self, el, amends, where="unit"):
        for c in el:
            k = cls(c)
            if c.tag == "section":
                self.section(c)
            elif k in ARTICLE:
                self.paragraf(c, amends)
            elif c.tag in HEADS or k in NOTES:
                pass
            elif k == "document-change":
                self.walk(c, c.get("data-document"), "document-change")
            else:
                if where == "unit":  # words outside any paragraf, e.g. a chapter's preamble: no row in SCHEMA 5
                    self.skip("outside paragraf", c)
                if any(cls(d) in ARTICLE or d.tag == "section" for d in c.iter()):
                    self.walk(c, amends, where)

    def section(self, el):
        name = el.get("data-name")
        head = next((c for c in el if c.tag in HEADS), None)
        title = norm(words(head)) if head is not None else None
        if name and name.startswith("§") and any(cls(c) in ("legalP", "numberedLegalP") for c in el):
            # SCHEMA 5: a §-section holding ledd is a paragraf; "§ 1-1. Virkeområde" → "Virkeområde"
            self.paragraf(el, self.amends, title=title and re.sub(r"^§\s*[^\s.]+\.\s*(–\s*)?", "", title))
            return
        self.para = None
        status = "repealed" if title and REPEALED.search(title) else self.status
        self.row("kapittel", "", name, status, el, title=title, unit=name)
        if name and name.startswith("vedlegg"):  # SCHEMA 9: the unit row only
            self.left_out["vedlegg content: paragrafs"] += sum(cls(d) in ARTICLE for d in el.iter())
            return
        self.units.append(name)
        self.walk(el, self.amends)
        self.units.pop()

    # --- paragrafs -----------------------------------------------------------------------------------------------
    def paragraf(self, el, amends, outer=None, title=None):
        future = cls(el) == "futureLegalArticle"
        self.para = el.get("data-name")
        if not self.para:
            self.skip("paragraf without data-name", el)
            return
        if el.tag != "section":
            head = next((c for c in el if cls(c) in HEADER), None)
            t = head.find(".//span[@class='legalArticleTitle']") if head is not None else None
            title = norm(words(t)) if t is not None else None
        status = "repealed" if title and REPEALED.search(title) else \
            "future" if future or outer == "future" else self.status
        unit = next((u for u in reversed(self.units) if u), None)
        r = self.row("paragraf", "", self.para, status, el, title=title, unit=unit)
        if future and amends:
            r["amends"] = amends
        n, para, ul, self.ul = 0, self.para, self.ul, collections.Counter()  # <ul> items counted per path
        for c in el:
            k = cls(c)
            if k == "legalP":
                n += 1
                self.block(c, f"ledd-{n}", "ledd", str(n), status)
            elif k == "numberedLegalP":
                n += 1
                self.numbered(c, f"ledd-{n}", status)
            elif c.tag in ("ol", "ul"):  # a list straight under the paragraf, no ledd around it
                self.list(c, "", status)
            elif k == "marginIdArticle":  # SCHEMA 9: a punkt row
                span = c.find("span[@class='data-marginOriginalId']")
                lab = label_of(words(span, False) if span is not None else None)
                self.item(c, f"punkt-{lab}", "punkt", lab, status)
            elif k in HEADER or k in NOTES or c.tag in HEADS:
                pass
            elif k in ARTICLE:  # a paragraf inside a paragraf: a future one, or one inside a future one
                self.paragraf(c, amends, status)
                self.para = para
            elif any(cls(d) in ARTICLE for d in c.iter()):  # a document-change holding a future paragraf
                self.walk(c, c.get("data-document") or amends, "in paragraf")
                self.para = para
            else:
                self.skip("paragraf", c)
        self.ul = ul

    def block(self, el, path, kind, label, status, title=None, text=None):
        """A ledd or avsnitt: one legalP and the lists inside it."""
        text = norm(words(el)) if text is None else text
        tail = norm(" ".join(words(c) for c in el if cls(c) == "leddfortsettelse"))
        self.row(kind, path, label, "elided" if text == ELIDED else status, el, title, text, tail)
        for c in el:
            if c.tag in ("ol", "ul"):
                self.list(c, path, status)

    def numbered(self, el, path, status):
        """A numberedLegalP: "(1) …", or "(1) (Heading)" over legalP avsnitt."""
        text = norm(re.sub(r"^\s*\(\s*\d+\s*[a-zA-Z]?\s*\)", "", words(el), count=1))
        tail = norm(" ".join(words(c) for c in el if cls(c) == "leddfortsettelse"))
        avsnitt = [c for c in el if cls(c) == "legalP"]
        title = None
        if avsnitt and text and re.fullmatch(r"\(.*\)", text):
            title, text = text[1:-1].strip(), None
        self.row("ledd", path, el.get("data-numerator"), "elided" if text == ELIDED else status, el, title, text,
                 tail)
        i = 0
        for c in el:
            if c in avsnitt:
                i += 1
                self.block(c, f"{path}/avsnitt-{i}", "avsnitt", str(i), status)
            elif c.tag in ("ol", "ul"):
                self.list(c, path, status)

    def list(self, el, path, status):
        kind = "punkt" if el.tag == "ul" else LIST_KIND.get(el.get("type"), "punkt")
        for li in el:
            self.ul[path] += el.tag == "ul"
            art = next(iter(li), None)
            if art is None or cls(art) != "listArticle":
                self.skip(el.tag, li)
                continue
            # SCHEMA 2: a <ul> item is punkt-N by position, whatever its data-name ("-", "•", "1.1."), counted on
            # across sibling <ul>s as Lovdata's own ids are (…-punkt-3 opens the second list), so no path repeats
            lab = str(self.ul[path]) if el.tag == "ul" else label_of(li.get("data-name") or li.get("value"))
            self.item(art, f"{path}/{kind}-{lab}" if path else f"{kind}-{lab}", kind, lab, status)

    def item(self, el, path, kind, label, status):
        """A list item or marginIdArticle: the words of its legalP/defaultP children, then their lists."""
        blocks = [c for c in el if cls(c) in ("legalP", "defaultP")]
        text = norm(" ".join(words(b) for b in blocks))
        tail = norm(" ".join(words(t) for b in blocks for t in b if cls(t) == "leddfortsettelse"))
        title = norm(" ".join(words(c) for c in el if cls(c) == "miscHeadline"))
        self.row(kind, path, label, "elided" if text == ELIDED else status, el, title, text, tail)
        for c in el:
            if c.tag in ("ol", "ul"):
                self.list(c, path, status)
            elif c in blocks:
                for lst in c:
                    if lst.tag in ("ol", "ul"):
                        self.list(lst, path, status)
            elif cls(c) not in ("miscHeadline", "data-marginOriginalId", "footnotereference"):
                self.skip(kind, c)


def files_of(args):
    for a in args:
        if os.path.isfile(a):
            yield a, os.path.basename(a)
            continue
        found = sorted(glob.glob(f"{a}/gjeldende-*/*/*.xml")) or sorted(glob.glob(f"{a}/*.xml"))
        for f in found:
            yield f, os.path.relpath(f, a)


def main(argv):
    out = "out"
    if "--out" in argv:
        i = argv.index("--out")
        out, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    os.makedirs(out, exist_ok=True)
    left_out, rows, docs, crashed = collections.Counter(), collections.Counter(), 0, []
    with open(f"{out}/catalogue.jsonl", "w", encoding="utf-8") as cat, \
            open(f"{out}/structure.jsonl", "w", encoding="utf-8") as st:
        for f, rel in files_of(argv or ["corpus"]):
            try:
                doc = Doc(ET.parse(f).getroot(), f, rel, left_out)
            except Exception as e:  # keep going; a crash is reported, never hidden
                crashed.append(f"{rel}: {type(e).__name__}: {e}")
                continue
            docs += 1
            cat.write(json.dumps(doc.catalogue, ensure_ascii=False) + "\n")
            for r in doc.rows:
                st.write(json.dumps(r, ensure_ascii=False) + "\n")
                rows[r["kind"], r["status"]] += 1
    print(f"{docs} documents, {sum(rows.values())} rows, {len(crashed)} crashed", file=sys.stderr)
    for (kind, status), n in sorted(rows.items()):
        print(f"  row {kind:10} {status:9} {n:>9,}", file=sys.stderr)
    for k, n in left_out.most_common():
        print(f"  left out  {n:>9,}  {k}", file=sys.stderr)
    for c in crashed:
        print("  CRASH", c, file=sys.stderr)
    return 1 if crashed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
