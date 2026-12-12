"""Write results/rules.jsonl.gz from lane D's rules.jsonl (SCHEMA.md section 8).

  python3 tools/export_rules.py RULES.jsonl out/i1/structure.jsonl results/rules.jsonl.gz

A rule whose quote is not in its own § but is in exactly one other § of the same act is moved there (the model
sometimes files a rule under the § next to it). Every other rule is kept as it is. The gzip has no timestamp and no file
name, so the same input gives the same bytes.
"""
import collections, gzip, json, re, sys

norm = lambda s: re.sub(r"\s+", " ", s or "").strip()


def main(rules_path, structure_path, out_path):
    nodes = collections.defaultdict(list)  # act -> [(para, path, text)]
    for line in open(structure_path, encoding="utf-8"):
        r = json.loads(line)
        if r["para"] and (r["text"] or r["tail"]):
            nodes[r["act"]].append((r["para"], r["path"], norm(f'{r["text"] or ""} {r["tail"] or ""}')))
    rules = [json.loads(line) for line in open(rules_path, encoding="utf-8")]
    count = collections.Counter()
    for r in rules:
        q = norm(r["quote"])
        if not q or any(p == r["para"] and q in t for p, _, t in nodes[r["act"]]):
            count["in its own §"] += 1
            continue
        hits = [(p, path) for p, path, t in nodes[r["act"]] if q in t]
        if len({p for p, _ in hits}) == 1:
            r["para"], r["path"] = hits[0]
            count["moved to the § that has the quote"] += 1
        else:
            count["kept: quote reworded or in several §"] += 1
    with open(out_path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as f:
        for r in rules:
            f.write((json.dumps(r, ensure_ascii=False) + "\n").encode("utf-8"))
    assert sum(count.values()) == len(rules)
    print(len(rules), "rules:", dict(count))


if __name__ == "__main__":
    main(*sys.argv[1:4])
