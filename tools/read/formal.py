"""Plan K step 3: translate one ministry's rules into formal form (SCHEMA.md 9) with the free model.

  python3 tools/read/formal.py                                   # Kommunal- og distriktsdepartementet
  python3 tools/read/formal.py --ministry "Klima- og miljødepartementet"
  python3 tools/read/formal.py --selftest                        # offline: packing, parsing and the quote check

Reads results/rules.jsonl.gz (lane D), out/structure.jsonl and out/catalogue.jsonl (as tools/read/run.py does), and the
key and model from .env. Sends each § of the ministry's acts in force that has a plikt, forbud, adgang or rettighet,
with its text and its rules, to prompts/formell.md. Writes out/formal/formal.jsonl, one row per rule, appended as each
request is answered, so a stop loses at most the requests in flight and a new start skips what is done.

Every value the model gives (`how`, each fact, exception and quantity) must come with words from the §; a row is kept
with `quotes_ok: false` when one of them is not in the § (case and quote marks aside), and gen_lean.py leaves such rows
out. Then: python3 tools/read/merge.py (step 4), and gen_lean.py --formal (step 5).
"""
import argparse, gzip, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402

KINDS = ("plikt", "forbud", "adgang", "rettighet")
CHARS = 60_000   # § text and rules per request: the answer is about as long as the rules it is given
S, arr, obj = run.S, run.arr, run.obj
N = {"type": ["number", "null"]}
run.SCHEMAS["formell"] = obj(formal=arr(obj(
    r=S, norm={"type": "string", "enum": list(KINDS)}, who=S, action=S, how={"anyOf": [{"type": "null"}, obj(lo=N, hi=N, unit=S)]}, facts=arr(S), exc=arr(S),
    qty=arr(obj(q=S, unit=S, lo=N, hi=N)), quotes=arr(S))))
run.SETTINGS["formell"] = (64_000, "low")


def ministry_acts(ministry):
    out = set()
    for l in open(os.path.join(run.ROOT, "out", "catalogue.jsonl"), encoding="utf-8"):
        c = json.loads(l)
        if ministry in (c.get("ministry") or []) and c["kind"] in ("lov", "forskrift") and c["status"] == "inForce":
            out.add(c["id"])
    return out


def rules_of(path, acts):
    """(line number, rule) for every rule of these acts with a kind that can clash."""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [(i, r) for i, l in enumerate(f) if (r := json.loads(l))["act"] in acts and r["norm"] in KINDS]


def items(rules, by_para):
    """One item per § in force with rules: the §, its rules, and its text with the rules under it."""
    got = {}
    for i, r in rules:
        ps = [p for p in by_para.get((r["act"], r["para"]), []) if p["status"] == "inForce"]
        if ps:
            got.setdefault(ps[0]["key"], (ps[0], []))[1].append((i, r))
    out = []
    for p, rs in got.values():
        lines = [f"R{i} [{r['norm']}] hvem: {r.get('who') or '–'}; hva: {r.get('what') or ''}; "
                 f"vilkår: {'; '.join(r.get('conditions') or []) or '–'}; unntak: {'; '.join(r.get('exceptions') or []) or '–'}; "
                 f"sitat: «{r.get('quote') or ''}» ({r.get('path') or '§'})" for i, r in rs]
        out.append({"key": p["key"], "p": p, "rules": dict(rs), "text": p["text"] + "\n\nREGLER:\n" + "\n".join(lines)})
    return out


def text(batch, catalogue):
    body, last = [], None
    for k, it in enumerate(batch, 1):
        if it["p"]["act"] != last:
            last = it["p"]["act"]
            body.append(f"\n## {last} · {catalogue[last]['title']}")
        body.append(f"### P{k}\n{it['text']}")
    return f"Dagens dato: {run.TODAY}.\n\nTEKST:\n" + "\n\n".join(body)


def rows(batch, ans):
    """The model's answer as formal.jsonl rows, each with its quotes checked against its §."""
    rule = {i: (it, r) for it in batch for i, r in it["rules"].items()}
    out = []
    for f in ans.get("formal") or []:
        m = re.fullmatch(r"R(\d+)", (f.get("r") or "").strip())
        if not m or int(m.group(1)) not in rule:
            continue
        it, r = rule[int(m.group(1))]
        how = f.get("how") if f.get("how") and (f["how"].get("lo") is not None or f["how"].get("hi") is not None) else None
        need = (1 if how else 0) + len(f.get("facts") or []) + len(f.get("exc") or []) + len(f.get("qty") or [])
        quotes = [q for q in f.get("quotes") or [] if q.strip()]
        ok = len(quotes) >= need and all(run.quote_ok(q, it["p"]["plain"]) for q in quotes)
        out.append({"rule": int(m.group(1)), "act": r["act"], "para": r["para"], "path": r.get("path") or "",
                    "norm": f.get("norm") if f.get("norm") in KINDS else r["norm"], "norm_read": r["norm"], "who": (f.get("who") or "").strip(), "action": (f.get("action") or "").strip(),
                    "how": how, "facts": f.get("facts") or [], "exc": f.get("exc") or [], "qty": f.get("qty") or [],
                    "quotes": quotes, "quotes_ok": ok, "quote": r.get("quote") or ""})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ministry", default="Kommunal- og distriktsdepartementet")
    ap.add_argument("--rules", default=os.path.join(run.ROOT, "results", "rules.jsonl.gz"))
    ap.add_argument("--out", default=os.path.join(run.ROOT, "out", "formal"))
    a = ap.parse_args()
    acts = ministry_acts(a.ministry)
    _, by_para, catalogue = run.load(acts)
    rules = rules_of(a.rules, acts)
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, "formal.jsonl")
    done = {r["rule"] for r in run.lines(path)}
    todo = [it for it in items(rules, by_para) if not set(it["rules"]) <= done]
    run.log(f"{a.ministry}: {len(acts)} acts, {len(rules)} rules that can clash, {len(done)} done, "
            f"{sum(len(it['rules']) for it in todo)} rules in {len(todo)} § to send")
    run.setup()

    def one(batch):
        def ask(b):
            got = rows(b, run.ask("formell", text(b, catalogue)))
            with run.LOCK:
                run.append(path, got)
            return got
        run.split_run(batch, ask, lambda it, why: run.log(f"skipped {it['key']}: {why}"))

    try:
        run.run_all(list(run.pack(todo, CHARS)), one)
    except run.Stop as e:
        run.log(str(e))
    got = run.lines(path)
    run.log(f"{len(got)} formal rules, {sum(not r['quotes_ok'] for r in got)} with a quote not in their § (left out), "
            f"{run.R['requests']} requests this run")


def selftest():
    p = {"key": "lov/1#a", "act": "lov/1", "para": "§1", "status": "inForce", "plain": "Kommunen skal svare innen 3 uker.",
         "text": "§1\n(ledd-1) Kommunen skal svare innen 3 uker."}
    its = items([(7, {"act": "lov/1", "para": "§1", "path": "ledd-1", "norm": "plikt", "who": "kommunen", "what": "svare",
                      "quote": "Kommunen skal svare"})], {("lov/1", "§1"): [p]})
    assert len(its) == 1 and "R7 [plikt]" in its[0]["text"] and "### P1" in text(its, {"lov/1": {"title": "Lov"}})
    good = {"r": "R7", "who": "kommunen", "action": "svare", "how": {"lo": None, "hi": 3, "unit": "uker"}, "facts": [],
            "exc": [], "qty": [], "quotes": ["innen 3 uker"]}
    assert rows(its, {"formal": [good]})[0]["quotes_ok"]
    assert not rows(its, {"formal": [{**good, "quotes": ["innen 5 uker"]}]})[0]["quotes_ok"]
    assert not rows(its, {"formal": [{**good, "facts": ["søknaden er komplett"]}]})[0]["quotes_ok"]   # a fact with no words
    assert rows(its, {"formal": [{**good, "r": "R8"}]}) == []
    fixed = rows(its, {"formal": [{**good, "norm": "forbud"}]})[0]
    assert fixed["norm"] == "forbud" and fixed["norm_read"] == "plikt"
    print("formal selftest: ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
