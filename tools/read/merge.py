"""Plan K step 4: which phrases in formal.jsonl mean the same party, action, fact or quantity.

  python3 tools/read/merge.py                         # out/formal/formal.jsonl -> out/formal/merges.jsonl
  python3 tools/read/merge.py --model intfloat/multilingual-e5-small --min 0.88 --near 5
  python3 tools/read/merge.py --selftest              # offline: candidates and grouping on made-up vectors

Lean compares parties, actions, facts and quantities by number, so two phrasings of one thing must get one number, or a
clash between them is never seen. This step finds them:
1. Vectors. Each distinct phrase is embedded with a free multilingual model run on this machine (sentence-transformers;
   the first run downloads the model, about 0.5 GB for the default). Only phrases of the same kind are compared.
2. Candidates. Each phrase's --near nearest phrases whose cosine similarity is at least --min.
3. Judge. The free model (prompts/samme.md) says for each candidate pair whether the two mean the same; when in doubt,
   no. Answers are checkpointed in out/formal/same.jsonl.
   Only phrases of at most MAX_WORDS words are compared.
4. Groups. Pairs judged the same are joined; each group's most frequent phrase is the name, and a phrase is merged
   into it only when that very pair was judged the same (no chains: a ~ b ~ c does not merge a into c).
   merges.jsonl has one row per merged phrase, with the pairs that joined it, so every merge can be read and reverted
   (delete the row, or set "to" to the phrase itself). gen_lean.py --merges writes the merges into Lean as data.
"""
import argparse, collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402

KINDS = ("who", "action", "fact", "qty")
MAX_WORDS = 6   # longer actions and facts are never merged: on the first ministry, the wrong merges were long phrases
N_PAIRS = 60   # pairs per request
run.SCHEMAS["samme"] = run.obj(par=run.arr(run.obj(id=run.S, same={"type": "boolean"}, reason=run.S)))
run.SETTINGS["samme"] = (16_000, "low")


def phrase(s):
    return " ".join(str(s or "").split()).lower()


def phrases(rows):
    """Each kind's phrases with how often they occur."""
    c = {k: collections.Counter() for k in KINDS}
    for r in rows:
        if r.get("quotes_ok") is False:
            continue
        c["who"][phrase(r["who"])] += 1
        c["action"][phrase(r["action"])] += 1
        for f in (r.get("facts") or []) + (r.get("exc") or []):
            c["fact"][phrase(f)] += 1
        for q in r.get("qty") or []:
            c["qty"][phrase(q["q"])] += 1
    return {k: {p: n for p, n in v.items() if p} for k, v in c.items()}


def candidates(names, vecs, near, least):
    """Pairs (i, j), i < j, where j is among i's `near` nearest (or i among j's) at cosine >= least. vecs are unit
    vectors as lists of floats."""
    out = set()
    for i, v in enumerate(vecs):
        sims = sorted(((sum(a * b for a, b in zip(v, w)), j) for j, w in enumerate(vecs) if j != i), reverse=True)
        for s, j in sims[:near]:
            if s >= least:
                out.add((min(i, j), max(i, j)))
    return sorted(out)


def groups(count, same_pairs):
    """Join the pairs judged the same; each group merges into its most frequent phrase (ties: the shortest, then
    alphabetical). Returns {phrase: (name, pairs that joined it)}."""
    up = {p: p for p in count}

    def root(p):
        while up[p] != p:
            up[p] = up[up[p]]
            p = up[p]
        return p
    same_pairs = [(a, b) for a, b in same_pairs if a in up and b in up]   # judged on another run's phrases
    for a, b in same_pairs:
        up[root(a)] = root(b)
    members = collections.defaultdict(list)
    for p in count:
        members[root(p)].append(p)
    out = {}
    for ps in members.values():
        if len(ps) < 2:
            continue
        name = min(ps, key=lambda p: (-count[p], len(p), p))
        for p in ps:
            if p != name and ((p, name) in same_pairs or (name, p) in same_pairs):
                out[p] = (name, [x for x in same_pairs if p in x])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--formal", default=os.path.join(run.ROOT, "out", "formal", "formal.jsonl"))
    ap.add_argument("--out", default=os.path.join(run.ROOT, "out", "formal"))
    ap.add_argument("--model", default="intfloat/multilingual-e5-small")
    ap.add_argument("--min", type=float, default=0.88)
    ap.add_argument("--near", type=int, default=5)
    a = ap.parse_args()
    from sentence_transformers import SentenceTransformer   # pip install sentence-transformers
    model = SentenceTransformer(a.model)
    by_kind = phrases(run.lines(a.formal))
    cands = []
    for k, count in by_kind.items():
        names = sorted(p for p in count if len(p.split()) <= MAX_WORDS)
        if len(names) < 2:
            continue
        vecs = model.encode([f"query: {n}" for n in names], normalize_embeddings=True).tolist()
        for i, j in candidates(names, vecs, a.near, a.min):
            cands.append({"id": f"M{len(cands) + 1}", "kind": k, "a": names[i], "b": names[j]})
        run.log(f"{k}: {len(names)} phrases, {sum(c['kind'] == k for c in cands)} candidate pairs")
    path = os.path.join(a.out, "same.jsonl")
    done = {(r["kind"], r["a"], r["b"]): r for r in run.lines(path)}
    todo = [c for c in cands if (c["kind"], c["a"], c["b"]) not in done]
    run.setup()

    def one(batch):
        ids = {f"M{i}": c for i, c in enumerate(batch, 1)}
        user = "PAR:\n" + "\n".join(f"{i} ({c['kind']}): «{c['a']}» / «{c['b']}»" for i, c in ids.items())
        ans = run.ask("samme", user)
        got = [{**ids[x["id"]], "same": bool(x["same"]), "reason": x.get("reason") or ""}
               for x in ans.get("par") or [] if x.get("id") in ids]
        with run.LOCK:
            run.append(path, got)
    try:
        run.run_all([todo[i:i + N_PAIRS] for i in range(0, len(todo), N_PAIRS)], one)
    except run.Stop as e:
        run.log(str(e))
    judged = run.lines(path)
    with open(os.path.join(a.out, "merges.jsonl"), "w", encoding="utf-8") as f:
        for k in KINDS:
            pairs = [(r["a"], r["b"]) for r in judged if r["kind"] == k and r["same"]]
            for p, (name, why) in sorted(groups(by_kind.get(k, {}), pairs).items()):
                f.write(json.dumps({"kind": k, "from": p, "to": name, "pairs": why}, ensure_ascii=False) + "\n")
    run.log(f"{len(judged)} pairs judged, {sum(r['same'] for r in judged)} the same; merges in {a.out}/merges.jsonl")


def selftest():
    rows = [{"who": "Kommunen", "action": "svare", "facts": ["søknaden er komplett"], "exc": [], "qty": []},
            {"who": "kommune", "action": "svare", "facts": [], "exc": [], "qty": [{"q": "alder"}]},
            {"who": "kommunen", "action": "svare", "quotes_ok": False}]
    ph = phrases(rows)
    assert ph["who"] == {"kommunen": 1, "kommune": 1} and ph["action"] == {"svare": 2} and ph["qty"] == {"alder": 1}
    vecs = [[1.0, 0.0], [0.99, 0.141], [0.0, 1.0]]
    assert candidates(["a", "b", "c"], vecs, 1, 0.9) == [(0, 1)]
    g = groups({"kommunen": 5, "kommune": 1, "departementet": 2}, [("kommune", "kommunen")])
    assert g == {"kommune": ("kommunen", [("kommune", "kommunen")])}
    chain = groups({"a": 3, "b": 2, "c": 1}, [("a", "b"), ("b", "c")])
    assert chain == {"b": ("a", [("a", "b"), ("b", "c")])}   # c was never judged the same as a
    assert groups({"a": 1}, [("a", "zz")]) == {}               # a pair from another ministry's judging
    print("merge selftest: ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
