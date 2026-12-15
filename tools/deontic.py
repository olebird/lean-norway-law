"""Plan K: rules in formal form (SCHEMA.md 9), grouped by party and action, and what Lean will find between them.

Used by tools/gen_lean.py --formal. `classify` mirrors `NoLaw.classify` (NoLaw/Kernel/Deontic.lean) step by step: the
generator writes the findings it expects into each module's `report` theorem and the kernel recomputes them, so a
difference between the two fails the build instead of passing silently.

    python3 tools/deontic.py --selftest
"""
import collections, json, re

MOD = {"plikt": "must", "forbud": "mustNot", "adgang": "may", "rettighet": "may"}
KEY_BASE = 1000000   # DNorm.key: who * KEY_BASE + act


def phrase(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


# ---------------- the mirror of NoLaw/Kernel/Deontic.lean (spans are (lo, hi), None for an open end)

def mem(s, v):
    return (s[0] is None or s[0] <= v) and (s[1] is None or v <= s[1])


def disjoint(a, b):
    return (a[1] is not None and b[0] is not None and a[1] < b[0]) or (b[1] is not None and a[0] is not None and b[1] < a[0])


def sub(a, b):
    return (b[0] is None or (a[0] is not None and b[0] <= a[0])) and (b[1] is None or (a[1] is not None and a[1] <= b[1]))


def meet(a, b):
    lo = max(a[0], b[0]) if a[0] is not None and b[0] is not None else (a[0] if a[0] is not None else b[0])
    hi = min(a[1], b[1]) if a[1] is not None and b[1] is not None else (a[1] if a[1] is not None else b[1])
    return (lo, hi)


def pick(s):
    return s[0] if s[0] is not None else (s[1] if s[1] is not None else 0)


def val(sit, q):
    return next((v for k, v in sit[1] if k == q), None)


def applies(r, sit):
    return (all(f in sit[0] for f in r["facts"]) and all(f not in sit[0] for f in r["exc"]) and
            all((v := val(sit, q)) is not None and mem(sp, v) for q, sp in r["qty"]))


def witness(a, b):
    qs = a["qty"] + b["qty"]
    out = []
    for q, _ in qs:
        s = (None, None)
        for k, sp in qs:
            if k == q:
                s = meet(s, sp)
        out.append((q, pick(s)))
    return (a["facts"] + b["facts"], out)


def incompatible(a, b):
    if a["who"] != b["who"] or a["act"] != b["act"]:
        return False
    m = (a["mod"], b["mod"])
    return (disjoint(a["how"], b["how"]) if m == ("must", "must") else sub(a["how"], b["how"]) if m == ("must", "mustNot")
            else sub(b["how"], a["how"]) if m == ("mustNot", "must") else False)


def clash(a, b):
    w = witness(a, b)
    return incompatible(a, b) and applies(a, w) and applies(b, w)


def permits(a, b):
    p, w = pick(meet(a["how"], b["how"])), witness(a, b)
    return (a["mod"] == "may" and b["mod"] == "mustNot" and a["who"] == b["who"] and a["act"] == b["act"] and
            mem(a["how"], p) and mem(b["how"], p) and applies(a, w) and applies(b, w))


def same(a, b):
    return all(a[k] == b[k] for k in ("mod", "who", "act", "how", "facts", "exc", "qty"))


def narrower(a, b):
    return (all(f in a["facts"] for f in b["facts"]) and all(f in a["exc"] for f in b["exc"]) and
            all(any(x == q and sub(s, sp) for x, s in a["qty"]) for q, sp in b["qty"]))


def level(r):
    return 1 if r["actid"].startswith("lov/") else 0


def date(r):
    return r["actid"][4 if r["actid"].startswith("lov/") else 10:][:10]


def refers(a, b):
    return (b["actid"], b.get("para", "")) in a.get("cites", [])


def winner(a, b):
    if level(a) > level(b):
        return (True, "superior")
    if level(b) > level(a):
        return (False, "superior")
    linked = refers(a, b) or refers(b, a)
    if linked and a["mod"] == "mustNot" and b["mod"] != "mustNot":
        return (True, "cited")
    if linked and b["mod"] == "mustNot" and a["mod"] != "mustNot":
        return (False, "cited")
    if refers(a, b) and not refers(b, a):
        return (False, "cited")
    if refers(b, a) and not refers(a, b):
        return (True, "cited")
    if narrower(a, b) and not narrower(b, a):
        return (True, "special")
    if narrower(b, a) and not narrower(a, b):
        return (False, "special")
    if date(b) < date(a):
        return (True, "later")
    if date(a) < date(b):
        return (False, "later")
    return None


def beyond_basis(a, b, w):
    if w == (True, "superior"):
        return a["actid"] in b["basis"]
    if w == (False, "superior"):
        return b["actid"] in a["basis"]
    return False


def same_para(a, b):
    return a["actid"] == b["actid"] and a.get("pi") == b.get("pi")


def classify(a, b):
    """(first, second, kind, winner, beyond basis, same paragraf) or None, as NoLaw.classify."""
    loc = same_para(a, b)
    if clash(a, b):
        w = winner(a, b)
        return (a, b, "clash", w, beyond_basis(a, b, w), loc)
    if permits(a, b):
        w = winner(a, b)
        return (a, b, "permits", w, beyond_basis(a, b, w), loc)
    if permits(b, a):
        w = winner(b, a)
        return (b, a, "permits", w, beyond_basis(b, a, w), loc)
    if same(a, b):
        return (a, b, "twice", None, False, loc)
    return None


def findings(bucket):
    return [f for i, a in enumerate(bucket) for b in bucket[i + 1:] if (f := classify(a, b))]


# ---------------- from rows to numbered rules

def span(x, scale=1):
    if not x:
        return (None, None)
    lo, hi = x.get("lo"), x.get("hi")
    return (None if lo is None else int(round(lo * scale)), None if hi is None else int(round(hi * scale)))


UNIT = {"uker": ("dager", 7), "uke": ("dager", 7), "dag": ("dager", 1), "døgn": ("dager", 1), "timer": ("timer", 1),
        "år": ("år", 1), "måneder": ("måneder", 1), "måned": ("måneder", 1), "kr": ("kroner", 1), "kroner": ("kroner", 1),
        "cm": ("mm", 10), "m": ("mm", 1000), "meter": ("mm", 1000), "mm": ("mm", 1), "m2": ("m2", 1), "prosent": ("prosent", 1)}


def unit(u):
    """A unit and the factor to its base (weeks become days, metres millimetres), so that one action's spans compare."""
    u = phrase(u)
    return UNIT.get(u, (u, 1))


def cites_of(refs):
    """For each paragraf (act, para): each node's path and the paragrafs (act, para) its references in force point to."""
    out = collections.defaultdict(lambda: collections.defaultdict(set))
    for r in refs:
        t, f = r.get("target") or {}, r.get("from") or {}
        if r.get("outcome") == "ok" and t.get("act") and t.get("para") and f.get("para"):
            out[(f["act"], f["para"])][f.get("path") or ""].add((t["act"], t["para"]))
    return out


def cites(by_para, act, para, path):
    """What a rule on this node cites: its node and every node below it (the whole § for a rule on the §)."""
    path = path or ""
    return sorted({c for x, cs in by_para.get((act, para), {}).items()
                   if not path or x == path or x.startswith(path + "/") for c in cs} - {(act, para)})


def number(rows, merges=(), basis_of=None, refs_by_node=None):
    """Rows of formal.jsonl to rules with numbered parties, actions, facts and quantities. A phrase is mapped through
    `merges` ({"kind", "from", "to"}) first; an action and a quantity carry their unit in their name, so spans in
    different units are never compared. Returns the rules (without id and place) and the vocabulary."""
    to = {(m["kind"], phrase(m["from"])): phrase(m["to"]) for m in merges}
    canon = lambda kind, s: to.get((kind, phrase(s)), phrase(s))
    out = []
    for r in rows:
        if r.get("norm") not in MOD or not r.get("who") or not r.get("action") or r.get("quotes_ok") is False:
            continue
        hu, hf = unit((r.get("how") or {}).get("unit"))
        qty = []
        for q in r.get("qty") or []:
            qu, qf = unit(q.get("unit"))
            qty.append((canon("qty", q["q"]) + (f" [{qu}]" if qu else ""), span(q, qf)))
        out.append({"row": r, "mod": MOD[r["norm"]], "who": canon("who", r["who"]),
                    "act": canon("action", r["action"]) + (f" [{hu}]" if hu and r.get("how") else ""),
                    "how": span(r.get("how"), hf), "facts": [canon("fact", f) for f in r.get("facts") or []],
                    "exc": [canon("fact", f) for f in r.get("exc") or []], "qty": qty,
                    "actid": r["act"], "para": r.get("para") or "",
                    "cites": cites(refs_by_node, r["act"], r.get("para") or "", r.get("path")) if refs_by_node else [],
                    "basis": sorted(set((basis_of or {}).get(r["act"], [])) | set(r.get("basis") or []))})
    vocab = {"who": sorted({r["who"] for r in out}), "act": sorted({r["act"] for r in out}),
             "facts": sorted({f for r in out for f in r["facts"] + r["exc"]}),
             "qty": sorted({q for r in out for q, _ in r["qty"]})}
    ix = {k: {x: i for i, x in enumerate(v)} for k, v in vocab.items()}
    for r in out:
        r["who"], r["act"] = ix["who"][r["who"]], ix["act"][r["act"]]
        r["facts"] = sorted(set(ix["facts"][f] for f in r["facts"]))
        r["exc"] = sorted(set(ix["facts"][f] for f in r["exc"]))
        r["qty"] = sorted(set((ix["qty"][q], sp) for q, sp in r["qty"]), key=lambda x: (x[0], str(x[1])))
    assert len(vocab["act"]) < KEY_BASE
    return out, vocab


def buckets(rules):
    """Rules grouped by party and action, in rising key order, numbered in that order."""
    g = collections.defaultdict(list)
    for r in rules:
        g[r["who"] * KEY_BASE + r["act"]].append(r)
    out, n = [], 0
    for k in sorted(g):
        for r in g[k]:
            r["id"], n = n, n + 1
        out.append((k, g[k]))
    return out


def basis_from_catalogue(rows):
    """Each act's hjemmel acts ("lov/2008-06-27-71/§29-4" gives "lov/2008-06-27-71")."""
    return {r["id"]: sorted({"/".join(h.split("/")[:2]) for h in r.get("hjemmel") or []}) for r in rows}


def selftest():
    must = lambda **k: {"mod": "must", "who": 0, "act": 0, "how": (None, None), "facts": [], "exc": [], "qty": [],
                        "actid": "lov/2008-06-27-71", "pi": 0, "basis": [], **k}
    a, b = must(), must(mod="mustNot")
    assert clash(a, b) and classify(a, b)[2] == "clash"
    assert not clash(must(facts=[1]), must(mod="mustNot", exc=[1]))                    # never in the same situation
    assert clash(must(how=(None, 21)), must(how=(28, None))) and not clash(must(how=(0, 21)), must(how=(0, 42)))
    assert clash(must(qty=[(0, (18, None))]), must(mod="mustNot", qty=[(0, (None, 20))]))   # at 18, 19 and 20
    assert not clash(must(qty=[(0, (18, None))]), must(mod="mustNot", qty=[(0, (None, 15))]))
    f = classify(must(mod="mustNot", actid="forskrift/2010-01-01-1", basis=["lov/2008-06-27-71"]), must())
    assert f[2] == "clash" and f[3] == (False, "superior") and f[4]
    g = classify(must(mod="mustNot"), must(mod="may", facts=[3]))
    assert g[2] == "permits" and g[0]["mod"] == "may" and g[3] == (True, "special")
    assert classify(must(), must())[2] == "twice" and classify(must(), must(who=1)) is None
    c = classify(must(mod="mustNot", para="§1", cites=[("lov/2008-06-27-71", "§2")]), must(para="§2"))
    assert c[3] == (True, "cited")   # the ban refers to the duty: it is an exception and prevails
    c = classify(must(para="§1", cites=[("lov/2008-06-27-71", "§2")]), must(para="§2", mod="mustNot"))
    assert c[3] == (False, "cited")   # the duty refers to the ban: the ban prevails
    by = cites_of([{"outcome": "ok", "from": {"act": "lov/1", "para": "§1", "path": p}, "target": {"act": "lov/1", "para": t}}
                   for p, t in (("ledd-2/nr-1", "§5"), ("ledd-3", "§6"), ("ledd-2", "§1"))])
    assert cites(by, "lov/1", "§1", "ledd-2") == [("lov/1", "§5")] and len(cites(by, "lov/1", "§1", "")) == 2
    assert classify(must(), must(mod="mustNot"))[5] and not classify(must(), must(mod="mustNot", pi=1))[5]
    rs, v = number([{"act": "lov/1", "norm": "plikt", "who": "Kommunen", "action": "svare", "how": {"hi": 3, "unit": "uker"}},
                    {"act": "lov/1", "norm": "plikt", "who": "kommunestyret", "action": "svare", "how": {"hi": 21, "unit": "dager"}}],
                   [{"kind": "who", "from": "Kommunestyret", "to": "kommunen"}])
    assert v["who"] == ["kommunen"] and rs[0]["how"] == rs[1]["how"] == (None, 21) and classify(*rs)[2] == "twice"
    print("deontic selftest: ok")


if __name__ == "__main__":
    import sys
    if "--selftest" in sys.argv:
        selftest()
