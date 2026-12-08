"""The reading pipeline's eval set (data/eval/, see its README.md).

  python3 tools/read/eval.py sample   # draws the 100 § into data/eval/items.jsonl (seeded, so it is reproducible)
  python3 tools/read/eval.py run      # the pipeline reads them at production batch size -> data/eval/pipeline.jsonl
  python3 tools/read/eval.py score    # precision and recall against data/eval/gold.jsonl -> data/eval/RESULTS.md
"""
import collections, json, os, random, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402

D = os.path.join(run.ROOT, "data", "eval")
SEED = 20261208
# Strata. Most § have no issue, so a purely random 100 would hold a handful of issues and say little about recall.
# Half the set is random; the other half is drawn from § that show a surface sign of a likely issue.
OUTDATED = re.compile(
    r"\b(fylkesmann\w*|Hedmark|Oppland|Hordaland|Sogn og Fjordane|Aust-Agder|Vest-Agder|Sør-Trøndelag|Nord-Trøndelag|"
    r"Viken|Vestfold og Telemark|Troms og Finnmark|Sosial- og helsedirektoratet|Justis- og politidepartementet|"
    r"Kommunal- og moderniseringsdepartementet|Kommunal- og regionaldepartementet|Fiskeri- og kystdepartementet|"
    r"Fiskeridepartementet|Fornyings-, administrasjons- og kirkedepartementet|Nærings- og handelsdepartementet|"
    r"Barne-, likestillings- og inkluderingsdepartementet|Miljøverndepartementet|Olje- og energidepartementet|"
    r"Arbeids- og sosialdepartementet|Statens forurensningstilsyn|Direktoratet for naturforvaltning|Rikstrygdeverket|"
    r"trygdekontor\w*|Aetat|Kredittilsynet|Post- og teletilsynet|Sosialdepartementet)\b", re.I)
DEADLINE = re.compile(r"\b(innen|senest|før|fram til|frem til|til og med|inntil)\s+(\d{1,2}\.\s+\w+\s+)?"
                      r"(19\d\d|20[01]\d|202[0-5])\b", re.I)
STRATA = [("random", 50, lambda p: True), ("outdated", 25, lambda p: OUTDATED.search(p["plain"])),
          ("deadline", 15, lambda p: DEADLINE.search(p["plain"])),
          ("dense", 10, lambda p: len(p["plain"]) > 1500 and len(re.findall(r"§", p["plain"])) >= 4)]


def sample():
    todo, by_para, catalogue = run.load()
    rng, items, used = random.Random(SEED), [], set()
    pool = [p for p in todo if len(p["text"]) <= 8000]
    for name, n, test in STRATA:
        hits = [p for p in pool if test(p)]
        rng.shuffle(hits)
        got = 0
        for p in hits:
            if got == n:
                break
            if p["act"] in used:  # one § per act, for spread
                continue
            used.add(p["act"])
            got += 1
            ctx = [d["text"] for d in run.definitions(p["act"], by_para) if d["key"] != p["key"]]
            items.append({"id": f"E{len(items) + 1:03d}", "stratum": name, "key": p["key"], "act": p["act"],
                          "act_title": catalogue[p["act"]]["title"], "para": p["para"], "text": p["text"],
                          "definitions": "\n\n".join(ctx) or None})
    with open(os.path.join(D, "items.jsonl"), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(i, ensure_ascii=False) + "\n" for i in items)
    with open(os.path.join(D, "items.md"), "w", encoding="utf-8") as f:  # the same, for reading in parts
        for i in items:
            f.write(f"\n\n# {i['id']} · {i['act']} {i['para']}\n\nAkt: {i['act_title']}\n\n```\n{i['text']}\n```\n")
            if i["definitions"]:
                f.write(f"\nDefinisjoner i samme akt:\n\n```\n{i['definitions']}\n```\n")
    print(collections.Counter(i["stratum"] for i in items), sum(len(i["text"]) for i in items), "chars")


def pipeline():
    """Read the 100 § as the full run would: 5 batches of 20, each filled with the § around them up to READ_CHARS."""
    items = [json.loads(l) for l in open(os.path.join(D, "items.jsonl"), encoding="utf-8")]
    todo, by_para, catalogue = run.load({i["act"] for i in items})
    at = {p["key"]: k for k, p in enumerate(todo)}
    items.sort(key=lambda i: at[i["key"]])  # corpus order, as the full run meets them
    run.setup()
    out = {i["key"]: {"id": i["id"], "key": i["key"], "stratum": i["stratum"], "flagged": [], "verdicts": {}}
           for i in items}
    for b in range(0, len(items), 20):
        keep = set()
        for i in items[b:b + 20]:  # a window of the act around the §, about READ_CHARS / 20 characters
            lo = hi = at[i["key"]]
            size = len(todo[lo]["text"])
            while size < run.READ_CHARS // 20:
                grew = False
                for k in (lo - 1, hi + 1):
                    if 0 <= k < len(todo) and todo[k]["act"] == i["act"] and size < run.READ_CHARS // 20:
                        lo, hi, size, grew = min(lo, k), max(hi, k), size + len(todo[k]["text"]), True
                if not grew:
                    break
            keep.update(range(lo, hi + 1))
        batch = [todo[k] for k in sorted(keep)]
        run.log(f"eval batch {b // 20 + 1}: {len(batch)} §, {sum(len(p['text']) for p in batch)} chars")
        rows = run.split_run(batch, lambda x: run.read_batch(x, by_para, catalogue),
                             lambda p, why: {"key": p["key"], "issues": [], "skipped": why})
        for r in rows:
            if r["key"] in out:
                out[r["key"]]["flagged"] = r["issues"]
    cands = [c for o in out.values() for c in o["flagged"] if c["quote_ok"]]
    para_of = {p["key"]: p for p in todo}
    for k in range(0, len(cands), run.CONFIRM_N):
        for v in run.split_run(cands[k:k + run.CONFIRM_N],
                               lambda x: run.confirm_batch(x, by_para, catalogue, para_of),
                               lambda c, why: {"id": c["id"], "verdict": "skipped", "reason": why}):
            out[v["id"].rsplit("#", 1)[0]]["verdicts"][v["id"]] = v
    with open(os.path.join(D, "pipeline.jsonl"), "w", encoding="utf-8") as f:
        f.writelines(json.dumps(o, ensure_ascii=False) + "\n" for o in sorted(out.values(), key=lambda o: o["id"]))
    run.log(f"eval: {len(cands)} flagged, {run.R['requests']} requests, {run.R['tokens_in']} tokens in")


def overlap(a, b):
    a, b = run.squash(a).strip(" .,;:\"'"), run.squash(b).strip(" .,;:\"'")
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    wa, wb = set(re.findall(r"\w+", a)), set(re.findall(r"\w+", b))
    return len(wa & wb) * 2 >= min(len(wa), len(wb))


def matches(pred, gold, one_to_one=True):
    """README's match rule: same item, same family, quotes overlap; each gold issue matches at most one prediction.
    one_to_one=False lets one found issue cover several gold issues (four county names in one quote)."""
    used, tp = set(), 0
    for g in gold:
        for k, x in enumerate(pred):
            if k not in used and run.FAMILY[x["kind"]] == run.FAMILY[g["kind"]] and overlap(x["quote"], g["quote"]):
                used.add(k) if one_to_one else None
                tp += 1
                break
    return tp


def score():
    load = lambda name: {r["id"]: r for r in map(json.loads, open(os.path.join(D, name), encoding="utf-8"))}
    items, gold, pipe = load("items.jsonl"), load("gold.jsonl"), load("pipeline.jsonl")
    preds = {
        "first reading (flagged)": {i: [c for c in pipe[i]["flagged"] if c["quote_ok"]] for i in items},
        "after second reading (confirmed)": {i: [c for c in pipe[i]["flagged"] if c["quote_ok"] and
                                                 pipe[i]["verdicts"].get(c["id"], {}).get("verdict") == "confirmed"]
                                             for i in items},
        "labeller A": {i: r["issues"] for i, r in load("labels_a.jsonl").items()},
        "labeller B": {i: r["issues"] for i, r in load("labels_b.jsonl").items()},
    }
    strata = ["all"] + list(dict.fromkeys(i["stratum"] for i in items.values()))
    pct = lambda a, b: f"{100 * a / b:.0f} %" if b else "–"
    out = ["# Eval results (AI-checked)", "",
           "Labelled by Claude (two blind labellers and an adjudicator), not by a human. Match rule and strata: "
           "README.md. TP = matched, FP = found but not in gold, FN = in gold but not found.", "",
           "The labeller rows show agreement with the adjudicated gold, which was built from their union, so they are "
           "not an independent measure; they are there to show how far two careful readers differ.", ""]
    for name, pr in preds.items():
        out += [f"## {name}", "", "| Stratum | § | Gold issues | Found | TP | FP | FN | Precision | Recall |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for st in strata:
            ids = [i for i in items if st == "all" or items[i]["stratum"] == st]
            g = sum(len(gold[i]["issues"]) for i in ids)
            f = sum(len(pr[i]) for i in ids)
            tp = sum(matches(pr[i], gold[i]["issues"]) for i in ids)
            out.append(f"| {st} | {len(ids)} | {g} | {f} | {tp} | {f - tp} | {g - tp} | {pct(tp, f)} | {pct(tp, g)} |")
        loose = sum(matches(pr[i], gold[i]["issues"], False) for i in items)
        fam = collections.Counter(run.FAMILY[g["kind"]] if g["kind"] not in ("deadlinePassed",) else "outdated: deadlines"
                                  for i in items for g in gold[i]["issues"])
        got = collections.Counter()
        for i in items:
            for g in gold[i]["issues"]:
                if matches(pr[i], [g], False):
                    got[run.FAMILY[g["kind"]] if g["kind"] != "deadlinePassed" else "outdated: deadlines"] += 1
        fam_of = lambda k: "outdated: deadlines" if k == "deadlinePassed" else run.FAMILY[k]
        rep, right = collections.Counter(), collections.Counter()
        for i in items:
            for x in pr[i]:
                rep[fam_of(x["kind"])] += 1
                right[fam_of(x["kind"])] += any(fam_of(g["kind"]) == fam_of(x["kind"]) and matches([x], [g], False)
                                                for g in gold[i]["issues"])
        out += ["", "Precision by family (right of reported): " + ", ".join(
            f"{f} {right[f]} of {n}" for f, n in sorted(rep.items())) + "."]
        out += ["Recall by family (a found issue may cover several gold issues here): " + ", ".join(
            f"{f.replace('outdated', 'outdated names', 1) if f == 'outdated' else f} {got[f]} of {n}"
            for f, n in sorted(fam.items())) + ".",
                f"Recall if one found issue may cover several gold issues in the same words (counted after the "
                f"strict rule, for the county lists): {loose} of {sum(fam.values())} ({pct(loose, sum(fam.values()))})."]
        hit = sum(1 for i in items if pr[i] and gold[i]["issues"])
        out += ["", f"By §: {sum(1 for i in items if pr[i])} § flagged, {sum(1 for i in items if gold[i]['issues'])} "
                f"§ with a gold issue, {hit} in both (precision {pct(hit, sum(1 for i in items if pr[i]))}, recall "
                f"{pct(hit, sum(1 for i in items if gold[i]['issues']))}).", ""]
    open(os.path.join(D, "RESULTS.md"), "w", encoding="utf-8").write("\n".join(out))
    print("\n".join(out))


def check(path):
    """A label file has all 100 items in order, known kinds, and quotes taken from the § itself."""
    items = [json.loads(l) for l in open(os.path.join(D, "items.jsonl"), encoding="utf-8")]
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    bad = [] if [r["id"] for r in rows] == [i["id"] for i in items] else ["ids are not E001…E100 in order"]
    for item, r in zip(items, rows):
        for x in r.get("issues", []):
            if x.get("kind") not in run.FAMILY:
                bad.append(f"{r['id']}: unknown kind {x.get('kind')!r}")
            if not run.quote_ok(x.get("quote", ""), item["text"]):
                bad.append(f"{r['id']}: quote not found in the §: {x.get('quote')!r}")
    print("\n".join(bad) or f"ok: {len(rows)} items, {sum(len(r['issues']) for r in rows)} issues")


if __name__ == "__main__":
    {"sample": sample, "run": pipeline, "score": score, "check": check}[sys.argv[1]](*sys.argv[2:])
