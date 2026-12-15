"""The reading pipeline's eval set (data/eval/, see its README.md).

  python3 tools/read/eval.py sample   # draws the 100 § into data/eval/items.jsonl (seeded, so it is reproducible)
  python3 tools/read/eval.py run      # the pipeline reads them at production batch size -> data/eval/pipeline.jsonl
  python3 tools/read/eval.py score    # precision and recall against data/eval/gold.jsonl -> data/eval/RESULTS.md
  python3 tools/read/eval.py check FILE                # a label file (issues or rules) is complete and quotes the §
  python3 tools/read/eval.py rules [PRED GOLD]         # rule extraction against rules_gold.jsonl: tables for RULES.md
  python3 tools/read/eval.py rules-pairs OUT.md        # the matched and unmatched rules, for the Claude judges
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
        for x in r.get("issues", r.get("rules", [])):
            if x.get("kind") not in run.FAMILY and x.get("norm") not in run.NORMS:
                bad.append(f"{r['id']}: unknown kind {x.get('kind') or x.get('norm')!r}")
            if not run.quote_ok(x.get("quote", ""), item["text"]):
                bad.append(f"{r['id']}: quote not found in the §: {x.get('quote')!r}")
    n = sum(len(r.get("issues", r.get("rules", []))) for r in rows)
    print("\n".join(bad) or f"ok: {len(rows)} items, {n} issues or rules")


# ---------------------------------------------------------------- rules (RULES.md)

def rule_pairs(pred, gold):
    """Pair the rules of one § one-to-one: first same kind with overlapping quotes, then same kind on the same line,
    then any kind with overlapping quotes (a kind mistake). Returns [(i, j)], unmatched pred, unmatched gold."""
    tests = [lambda x, g: x["norm"] == g["norm"] and overlap(x["quote"], g["quote"]),
             lambda x, g: x["norm"] == g["norm"] and x["path"] and x["path"] == g["path"],
             lambda x, g: overlap(x["quote"], g["quote"])]
    pairs, up, ug = [], set(range(len(pred))), set(range(len(gold)))
    for t in tests:
        for j in sorted(ug):
            i = next((i for i in sorted(up) if t(pred[i], gold[j])), None)
            if i is not None:
                pairs.append((i, j))
                up.discard(i)
                ug.discard(j)
    return pairs, sorted(up), sorted(ug)


def folded(x, others):
    """An unntak norm on one side that the other side wrote as an exceptions entry of a rule on the same line."""
    return x["norm"] == "unntak" and any(o["exceptions"] and (o["path"] == x["path"] or overlap(o["quote"], x["quote"]))
                                         for o in others)


def rules_table(pred_name="rules_model.jsonl", gold_name="rules_gold.jsonl"):
    load = lambda name: {r["id"]: r for r in map(json.loads, open(os.path.join(D, name), encoding="utf-8"))}
    items, pred, gold = load("items.jsonl"), load(pred_name), load(gold_name)
    plain = {i: " ".join(re.sub(r"^\([^)]*\) ?", "", l) for l in it["text"].split("\n")) for i, it in items.items()}
    pct = lambda a, b: f"{100 * a / b:.0f} %" if b else "–"
    n_pred, n_gold, conf = collections.Counter(), collections.Counter(), collections.Counter()
    tp, fold_p, fold_g, quotes = collections.Counter(), 0, 0, collections.Counter()
    for i in items:
        P, G = pred[i]["rules"], gold[i]["rules"]
        pairs, up, ug = rule_pairs(P, G)
        n_pred.update(x["norm"] for x in P)
        n_gold.update(g["norm"] for g in G)
        for a, b in pairs:
            conf[G[b]["norm"], P[a]["norm"]] += 1
            tp[P[a]["norm"]] += P[a]["norm"] == G[b]["norm"]
        for a in up:
            conf["–", P[a]["norm"]] += 1
            fold_p += folded(P[a], G)
        for b in ug:
            conf[G[b]["norm"], "–"] += 1
            fold_g += folded(G[b], P)
        for x in P:
            q = x["quote"]
            quotes["exact" if q and q in plain[i] else "same after quote marks, dashes, case" if run.quote_ok(q, plain[i])
                   else "from the definitions shown" if items[i]["definitions"] and run.quote_ok(q, items[i]["definitions"])
                   else "from another § in the batch" if any(run.quote_ok(q, plain[k]) for k in items if k != i)
                   else "not in the text"] += 1
    m, P_all, G_all = sum(v for (g, p), v in conf.items() if "–" not in (g, p)), sum(n_pred.values()), sum(n_gold.values())
    out = [f"Rules: {P_all} from the model, {G_all} in gold, {m} paired (either kind).", "",
           f"Found at all, kind aside: precision {pct(m, P_all)} ({m} of {P_all}), recall {pct(m, G_all)} ({m} of {G_all}).",
           f"Same kind too: precision {pct(sum(tp.values()), P_all)}, recall {pct(sum(tp.values()), G_all)}.", "",
           "| Kind | Model | Gold | Right | Precision | Recall |", "|---|---:|---:|---:|---:|---:|"]
    for k in run.NORMS:
        if n_pred[k] or n_gold[k]:
            small = " (n < 5)" if min(n_pred[k], n_gold[k]) < 5 else ""
            out.append(f"| {k}{small} | {n_pred[k]} | {n_gold[k]} | {tp[k]} | {pct(tp[k], n_pred[k])} | {pct(tp[k], n_gold[k])} |")
    kinds = [k for k in run.NORMS if n_pred[k] or n_gold[k]] + ["–"]
    out += ["", "Pairs by kind (rows: gold, columns: model; – = no partner):", "",
            "| gold \\ model | " + " | ".join(kinds) + " |", "|---|" + "---:|" * len(kinds)]
    out += [f"| {g} | " + " | ".join(str(conf[g, p] or "") for p in kinds) + " |" for g in kinds]
    out += ["", f"Unpaired unntak written as an exceptions entry by the other side: {fold_g} in gold, {fold_p} from the "
            f"model.", "", "Quotes (model): " + ", ".join(f"{k} {v}" for k, v in quotes.most_common()) + "."]
    return "\n".join(out)


def judged_table(judged_name="rules_judged.jsonl"):
    """The Claude judges' view (rules-pairs input): fields of the paired rules, and what the unpaired ones are."""
    J = [json.loads(l) for l in open(os.path.join(D, judged_name), encoding="utf-8")]
    gold = {r["id"]: r for r in map(json.loads, open(os.path.join(D, "rules_gold.jsonl"), encoding="utf-8"))}
    pred = {r["id"]: r for r in map(json.loads, open(os.path.join(D, "rules_model.jsonl"), encoding="utf-8"))}
    pct = lambda a, b: f"{100 * a / b:.0f} %" if b else "–"
    pairs = [x for j in J for x in j["pairs"]]
    ok = [x for x in pairs if x.get("pair_ok", True)]
    mo = collections.Counter(x["class"] for j in J for x in j["model_only"])
    go = collections.Counter(x["class"] for j in J for x in j["gold_only"])
    kind = collections.Counter(x["kind"] for x in ok if x.get("kind"))
    n_pred, n_gold = sum(len(r["rules"]) for r in pred.values()), sum(len(r["rules"]) for r in gold.values())
    out = [f"Pairs the judges found wrong (not the same norm): {len(pairs) - len(ok)} of {len(pairs)}; dropped below.",
           "", f"Content precision (paired, or a real norm the gold lacks): {pct(len(ok) + mo['real'], n_pred)} "
           f"({len(ok) + mo['real']} of {n_pred}). Model-only rules: " +
           ", ".join(f"{k} {v}" for k, v in mo.most_common()) + ".",
           f"Content recall (paired, or said inside a broader model rule): {pct(len(ok) + go['merged'], n_gold)} "
           f"({len(ok) + go['merged']} of {n_gold}). Gold-only rules: " +
           ", ".join(f"{k} {v}" for k, v in go.most_common()) + ".",
           "Where the kinds differ in a pair: " + ", ".join(f"{k} {v}" for k, v in kind.most_common()) + ".", "",
           "| Field (paired rules) | Right | Partial | Wrong |", "|---|---:|---:|---:|"]
    for f in ("who", "what", "conditions", "exceptions"):
        c = collections.Counter(x[f] for x in ok)
        out.append(f"| {f} | {c['right']} ({pct(c['right'], len(ok))}) | {c['partial']} | {c['wrong']} |")
    return "\n".join(out)


def rules(pred_name="rules_model.jsonl", gold_name="rules_gold.jsonl"):
    print(rules_table(pred_name, gold_name))
    if pred_name == "rules_model.jsonl" and os.path.exists(os.path.join(D, "rules_judged.jsonl")):
        print("\n" + judged_table())


def rules_pairs(out_path, pred_name="rules_model.jsonl", gold_name="rules_gold.jsonl"):
    """One section per §: the text, then G1… (gold) and M1… (model), and the pairs the match rule made."""
    load = lambda name: {r["id"]: r for r in map(json.loads, open(os.path.join(D, name), encoding="utf-8"))}
    items, pred, gold = load("items.jsonl"), load(pred_name), load(gold_name)
    show = lambda r: json.dumps({k: r[k] for k in ("path", "norm", "who", "what", "conditions", "exceptions", "quote")},
                                ensure_ascii=False)
    with open(out_path, "w", encoding="utf-8") as f:
        for i, it in items.items():
            P, G = pred[i]["rules"], gold[i]["rules"]
            pairs, up, ug = rule_pairs(P, G)
            f.write(f"\n\n# {i} · {it['act']} {it['para']}\n\n```\n{it['text']}\n```\n\nGold:\n")
            f.writelines(f"- G{k + 1}: {show(g)}\n" for k, g in enumerate(G))
            f.write("\nModel:\n")
            f.writelines(f"- M{k + 1}: {show(x)}\n" for k, x in enumerate(P))
            f.write("\nPairs: " + (", ".join(f"M{a + 1}–G{b + 1}" for a, b in sorted(pairs)) or "none") +
                    f". Model only: {', '.join(f'M{a + 1}' for a in up) or 'none'}. "
                    f"Gold only: {', '.join(f'G{b + 1}' for b in ug) or 'none'}.\n")


if __name__ == "__main__":
    {"sample": sample, "run": pipeline, "score": score, "check": check, "rules": rules,
     "rules-pairs": rules_pairs}[sys.argv[1]](*sys.argv[2:])
