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
