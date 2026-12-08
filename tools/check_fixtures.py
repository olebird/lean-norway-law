"""Check the fixtures against SCHEMA.md, and optionally compare a parser's output with them.

  python3 tools/check_fixtures.py                      # fixtures are well-formed
  python3 tools/check_fixtures.py --against out.jsonl  # lane A: its structure.jsonl matches the fixtures
"""
import glob, json, re, sys

KINDS = {"kapittel", "paragraf", "ledd", "avsnitt", "nr", "bokstav", "romertall", "punkt"}
STATUS = {"inForce", "repealed", "future", "elided"}
ACT = re.compile(r"^(lov|forskrift)/\d{4}-\d{2}-\d{2}(-\d+)?(-nn)?$")
SEG = r"(nr|bokstav|romertall|punkt)-[0-9A-Za-zæøå.]+"  # dots: marginIdArticle labels (punkt-1.2.1)
PATH = re.compile(rf"^(ledd-\d+(/avsnitt-\d+)?(/{SEG})*|{SEG}(/{SEG})*)?$")  # a list may sit directly under the paragraf
KEY = ("act", "para", "path", "kind", "label", "status", "title", "text_prefix", "tail_prefix")


def check(rows, name):
    errs, ledd = [], {}
    for i, r in enumerate(rows, 1):
        where = f"{name}:{i}"
        if not ACT.match(r["act"]):
            errs.append(f"{where} bad act {r['act']}")
        if r["kind"] not in KINDS or r["status"] not in STATUS:
            errs.append(f"{where} bad kind/status {r['kind']}/{r['status']}")
        if not PATH.match(r["path"]):
            errs.append(f"{where} bad path {r['path']!r}")
        if (r["kind"] == "kapittel") != (r["para"] is None):
            errs.append(f"{where} kapittel rows and only they have para null")
        if r["kind"] == "ledd":  # ledd counted by position: 1, 2, 3 … within each paragraf
            n = ledd.get(r["para"], 0) + 1
            if r["path"] != f"ledd-{n}":
                errs.append(f"{where} ledd out of order: {r['path']} after ledd-{n - 1}")
            ledd[r["para"]] = n
        elif r["kind"] == "paragraf":
            ledd[r["para"]] = 0
    return errs


def main_body(rows):  # fixtures cover each act's main body: stop at its first annex or unnamed trailing unit
    done, out = set(), []
    for r in rows:
        if r["act"] in done:
            continue
        if r["kind"] == "kapittel" and (r["label"] is None or r["label"].startswith("vedlegg")):
            done.add(r["act"])
            continue
        out.append(r)
    return out


def norm(r):
    r = dict(r)
    r.setdefault("text_prefix", (r.get("text") or "")[:40])
    r.setdefault("tail_prefix", (r.get("tail") or "")[:40] or None)
    return tuple(r.get(k) or None for k in KEY)


errs, expected = [], []
for f in sorted(glob.glob("fixtures/expected/*.structure.jsonl")):
    rows = [json.loads(l) for l in open(f, encoding="utf-8")]
    errs += check(rows, f)
    expected += rows
for e in errs:
    print(e)
print(f"{len(expected)} fixture rows, {len(errs)} schema errors")

if "--against" in sys.argv:
    got = [json.loads(l) for l in open(sys.argv[sys.argv.index("--against") + 1], encoding="utf-8")]
    acts = {r["act"] for r in expected}
    want = [norm(r) for r in expected]
    have = [norm(r) for r in main_body(got) if r["act"] in acts]
    missing, extra = [w for w in want if w not in have], [h for h in have if h not in want]
    for m in missing[:20]:
        print("missing", m)
    for x in extra[:20]:
        print("extra  ", x)
    print(f"against: {len(missing)} missing, {len(extra)} extra")
    errs += missing + extra
sys.exit(1 if errs else 0)
