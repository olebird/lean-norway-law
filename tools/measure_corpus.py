"""Count what is in corpus/ so the plan and the LLM budget rest on numbers. Usage: python3 tools/measure_corpus.py [corpus]"""
import collections, glob, html, re, sys

KIND = {"nl": "lov", "sf": "forskrift", "del": "delegering", "ins": "instruks", "stv": "stortingsvedtak"}
root = sys.argv[1] if len(sys.argv) > 1 else "corpus"
c = collections.Counter()
lang = collections.Counter()
for f in glob.glob(f"{root}/gjeldende-*/*/*.xml"):
    s = open(f, encoding="utf-8").read()
    kind = KIND[f.split("/")[-2]]
    body = s[s.find("<main"):]
    c[f"docs.{kind}"] += 1
    m = re.search(r'<html[^>]*lang="(\w+)"', s)
    lang[m.group(1) if m else "?"] += 1
    c["para"] += body.count('class="legalArticle"')
    # ponytail: regex count, not a parse; good enough for sizing, lane A gives exact numbers
    c["para.repealed"] += len(re.findall(r'legalArticleTitle">\((?:Opphevet|Oppheva)\)<', body))
    c["para.future"] += body.count('class="futureLegalArticle"')
    c["ledd.approx"] += len(re.findall(r'id="[^"]*-(?:paragraf|artikkel)-[^"-]+-(?:ledd|nummer)-\d+"', body))
    c["list_items"] += body.count('class="listArticle"')
    c["ledd_continuations"] += body.count('class="leddfortsettelse"')
    for t in re.findall(r'<a href="(lov|forskrift|eu)/', body):
        c[f"links.{t}"] += 1
    hj = re.search(r'<dd class="basedOn">(.*?)</dd>', s, re.S)
    if hj:
        c[f"hjemmel.docs.{kind}"] += 1
        c["hjemmel.targets"] += hj.group(1).count("<a href=")
    text = re.sub(r'<article class="changesToParent">.*?</article>', "", body, flags=re.S)
    c["chars"] += len(html.unescape(re.sub(r"<[^>]+>", "", text)))

for k in sorted(c):
    print(f"{k:28} {c[k]:>12,}")
print(f"{'tokens.rough (chars/4)':28} {c['chars'] // 4:>12,}")
print("lang", dict(lang))
