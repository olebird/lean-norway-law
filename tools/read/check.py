"""Check the issues that need reading (`medium` in results/mechanical.csv) with an OpenRouter model: two readings each.

  python3 tools/read/check.py              # every medium issue; an issue is confirmed when both readings say real
  python3 tools/read/check.py --calibrate  # the issues Claude agents checked (results/checks/): how often we agree
  python3 tools/read/check.py --selftest

The key and model come from .env (tools/read/ui.py sets them). Each answer goes to out/read/check.jsonl as it comes, so
a stopped run (Stop, SIGTERM, the free daily cap) picks up where it left off. Progress goes to out/read/progress.json,
which the page shows. Both readings, with reasons, go to results/medium-checked.csv: confirmed (both say real),
split (one does) or rejected (neither).
"""
import collections, concurrent.futures, csv, glob, json, os, re, signal, sys, threading, time, urllib.error, urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui import DEFAULT_MODEL, KEY, MODEL, PROGRESS, ROOT, read_env  # noqa: E402

API = "https://openrouter.ai/api/v1/chat/completions"
OUT = os.path.join(ROOT, "out", "read")
LOG = os.path.join(OUT, "check.jsonl")
DATA = os.path.join(ROOT, "out", "i1") if os.path.isdir(os.path.join(ROOT, "out", "i1")) else os.path.join(ROOT, "out")
SKIP = {"footnotereference", "footnotes", "changesToParent"}
BLOCK = {"article", "p", "li", "ol", "ul", "h3", "h4", "h5", "div", "section", "table", "tr", "dd", "dt"}
VERDICTS = ("real", "not_an_issue", "misread")
PER_MINUTE = 18  # OpenRouter's free models allow 20 a minute
STOP = threading.Event()

NOTES = """Notes on Norwegian citation style: "første/annet/tredje ledd" = 1st/2nd/3rd paragraph of the §; "nr." =
numbered item; "bokstav" = lettered item; "punktum" = sentence. A ledd may be numbered "(1)" or "1.", and then "§ 5
nr. 2" may mean the 2nd numbered ledd. Lists may sit inside a ledd, and a list item may hold its own ledd. When the
sentence names another act earlier ("i lov X § 3 og § 5"), a later bare § usually belongs to that act; "samme lov",
"loven", "forskriften" point back to an act named before. "§§ 3 til 5" and "§ 6-10" written for §§ 6 to 10 are
ranges. "å" before a verb is the infinitive marker, not a letter. An old regulation may cite an old act of the same
name. The tool's path words: ledd-N = Nth ledd, nr-N = item N, bokstav-x = letter x, punkt-N = list item N."""

ASK_A = """A tool checked the references in Norwegian law and flagged this one.

{material}

Decide which is true:
- "real": the words cite a provision that does not exist (or is repealed), and the citing text means that provision.
  A drafting fault someone at Lovdata or the ministry would want to fix.
- "not_an_issue": the cited provision exists (perhaps numbered or nested differently than the tool expected), or an
  old provision is cited on purpose (a transitional rule, history, a rule for a past year).
- "misread": the tool read the words wrong (wrong act, wrong §, a range, a word taken as a letter, a dropped letter).

{notes}

Answer with one JSON object only: {{"verdict": "real" | "not_an_issue" | "misread", "reason": "<one sentence>"}}"""

ASK_B = """Read this citation from Norwegian law slowly, in two steps.

{material}

Step 1: say exactly which act, §, ledd and item the quoted words cite. Read the whole sentence around them first.
Step 2: say whether that provision is in the text given above (it may be numbered or nested differently).
Then give a verdict: "real" if the words cite something that does not exist or is repealed, and the text means it;
"not_an_issue" if it exists or is cited on purpose though old; "misread" if the tool's reading of the words is wrong.

{notes}

Answer with one JSON object only:
{{"cites": "<act § ledd item>", "found_in_text": true | false, "verdict": "real" | "not_an_issue" | "misread",
"reason": "<one sentence>"}}"""


# --- the material: the citing words and the target's text, from Lovdata's XML ----------------------------------------
def text_of(e):
    """Words of an element, one block per line, list items with their label ("a.", "2.")."""
    out = []

    def walk(x):
        if x.get("class") in SKIP:
            return
        if x.tag == "li":
            out.append("\n" + (x.get("data-name") or "") + "\x01")   # the item's words follow on the same line
        elif x.tag in BLOCK:
            out.append("\n")
        out.append(x.text or "")
        for c in x:
            walk(c)
            out.append(c.tail or "")
    walk(e)
    s = re.sub(r"\x01\s*", " ", "".join(out))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t\r]+", " ", s)).strip()


class Corpus:
    def __init__(self):
        self.cat = {d["id"]: d for d in map(json.loads, open(os.path.join(DATA, "catalogue.jsonl"), encoding="utf-8"))}
        self.roots = collections.OrderedDict()

    def root(self, act):
        if act not in self.cat:
            return None
        if act not in self.roots:
            if len(self.roots) > 64:
                self.roots.popitem(last=False)
            self.roots[act] = ET.parse(os.path.join(ROOT, "corpus", self.cat[act]["file"])).getroot()
        return self.roots[act]

    def para(self, act, p):
        r = self.root(act)
        if r is None or not p:
            return None
        want = p.lower()
        for e in r.iter():
            if (e.get("data-name") or "").lower() == want and e.tag in ("article", "section"):
                return e
        return None

    def near(self, act, p):
        """The act's § numbers around p, for a § the act lacks."""
        r = self.root(act)
        names = [e.get("data-name") for e in r.iter() if (e.get("data-name") or "").startswith("§") and e.tag == "article"]
        m = re.match(r"§(\d+)", p or "")
        if not m:
            return names[:40]
        n = int(m.group(1))
        close = [x for x in names if (k := re.match(r"§(\d+)", x)) and abs(int(k.group(1)) - n) <= 2]
        return close[:60] or names[:40]

    def header(self, act):
        r = self.root(act)
        dd = r.find(".//header/dl/dd[@class='basedOn']") if r is not None else None
        return text_of(dd) if dd is not None else ""

    def title(self, act):
        return self.cat.get(act, {}).get("title", "")


def window(text, quote, size):
    """The part of the text around the quote."""
    if len(text) <= size:
        return text
    i = text.find(quote[:40]) if quote else -1
    lo = max(0, (i if i >= 0 else 0) - size // 2)
    return ("…" if lo else "") + text[lo:lo + size] + "…"


def split_target(points_to):
    act = para = path = unit = None
    for tok in (points_to or "").split():
        if "/" in tok and not tok.startswith("§") and act is None and re.match(r"(lov|forskrift)/", tok):
            act = tok
        elif tok.startswith("§"):
            para = tok
        elif para and path is None:
            path = tok
        elif re.match(r"(kap|del)", tok):
            unit = tok
    return act, para, path, unit


def material(c, row):
    act, where, quote = row["act"], row["where"], row["quote"]
    head = where.startswith("(header") or not where
    cp = None if head else where.split()[0]
    if head:
        citing = f"The regulation's legal basis (hjemmel) in its header:\n{c.header(act)}"
    else:
        e = c.para(act, cp)
        citing = window(text_of(e), quote, 3000) if e is not None else "(not found)"
    ta, tp, tpath, tunit = split_target(row["points_to"])
    parts = [f"Citing provision: {act} ({c.title(act)}), {where or 'header'}",
             f"Quoted words: «{quote}»",
             f"The tool read them as: {row['points_to']}",
             f"The tool's claim: {row['claim']}", "", f"Text of the citing provision:\n{citing}", ""]
    if ta and tp:
        e = c.para(ta, tp)
        if e is not None:
            parts.append(f"Text of the target, {ta} ({c.title(ta)}) {tp}:\n{window(text_of(e), '', 7000)}")
        elif c.root(ta) is not None:
            parts.append(f"The target act {ta} ({c.title(ta)}) has no {tp} in its text. Its §§ with a close number: "
                         + ", ".join(c.near(ta, tp)))
        else:
            parts.append(f"The target act {ta} is not in Lovdata's open data of laws in force.")
        if ta != act and cp and (own := c.para(act, tp)) is not None:
            parts.append(f"\nThe citing act has its own {tp} too:\n{window(text_of(own), '', 2500)}")
    elif ta and tunit:
        parts.append(f"The target is {tunit} in {ta} ({c.title(ta)}).")
    return "\n".join(parts)


# --- asking ----------------------------------------------------------------------------------------------------------
class Limiter:
    def __init__(self, per_minute):
        self.gap, self.next, self.lock = 60.0 / per_minute, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            t = max(time.time(), self.next)
            self.next = t + self.gap
        time.sleep(max(0.0, t - time.time()))


class DailyCap(Exception):
    pass


def parse_answer(text):
    """The last JSON object in the answer that has a known verdict, or None."""
    for m in reversed(list(re.finditer(r"\{[^{}]*\}", text or "", re.S))):
        try:
            d = json.loads(m.group(0))
        except ValueError:
            continue
        if d.get("verdict") in VERDICTS:
            return d
    return None


def ask(key, model, prompt, limiter):
    # max_tokens covers the model's thinking too: at 3,000 a third of the answers ran out before the JSON
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 12000, "reasoning": {"effort": "low"},
                       "usage": {"include": True},
                       "messages": [{"role": "system", "content": "You check machine-found issues in Norwegian "
                                     "legislation. Answer with one JSON object only."},
                                    {"role": "user", "content": prompt}]}).encode()
    for attempt in range(6):
        if STOP.is_set():
            return None
        limiter.wait()
        req = urllib.request.Request(API, body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                                 "X-Title": "lean-norway-law issue check"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:400]
            if e.code == 429 and "per-day" in msg:
                raise DailyCap("the free models' daily cap is reached; Start again tomorrow")
            if e.code == 402:
                raise DailyCap("the key has no credit left")
            time.sleep(float(e.headers.get("Retry-After") or 0) or min(120, 10 * 2 ** attempt))
            continue
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(min(120, 10 * 2 ** attempt))
            continue
        if d.get("error"):
            if "per-day" in str(d["error"]):
                raise DailyCap("the free models' daily cap is reached; Start again tomorrow")
            time.sleep(min(120, 10 * 2 ** attempt))
            continue
        content = ((d.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        u = d.get("usage") or {}
        ans = parse_answer(content)
        if ans is None and attempt < 1:
            continue   # a broken answer: ask once more
        return {"answer": ans, "raw": content[-600:], "tokens_in": u.get("prompt_tokens", 0),
                "tokens_out": u.get("completion_tokens", 0), "cost": u.get("cost") or 0}
    return None


# --- the run ---------------------------------------------------------------------------------------------------------
def load_rows(calibrate):
    if calibrate:   # every issue a Claude agent checked (results/checks/), with its verdict
        rows = {}
        for f in sorted(glob.glob(os.path.join(ROOT, "results", "checks", "*.csv"))):
            for r in csv.DictReader(open(f, encoding="utf-8")):
                rows.setdefault(r["id"], {"id": r["id"], "act": r["where_act"], "where": r["where"], "quote": r["quote"],
                                          "points_to": r["points_to"], "claim": r["claim"], "expected": r["verdict"]})
        return list(rows.values())
    return [{"id": r["id"], "act": r["act"], "where": r["where"], "quote": r["quote"], "points_to": r["points_to"],
             "claim": r["issue"], "lovdata": r["lovdata"]} for r in csv.DictReader(open(os.path.join(ROOT, "results", "mechanical.csv"),
                                                                 encoding="utf-8")) if r["confidence"] == "medium"]


def write_progress(p):
    p["updated"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    tmp = PROGRESS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    os.replace(tmp, PROGRESS)


def score(rows, got):
    """Agreement with Claude's verdicts, for the calibration."""
    pairs = [(r["expected"], got[r["id"]]) for r in rows if r["id"] in got and all(got[r["id"]])]
    if not pairs:
        return {}
    kept = [e for e, (a, b) in pairs if a == b == "real"]
    real = [1 for e, _ in pairs if e == "real"]
    return {"n": len(pairs),
            "a_agrees": sum(e == a for e, (a, b) in pairs), "b_agrees": sum(e == b for e, (a, b) in pairs),
            "kept": len(kept), "kept_real": kept.count("real"), "claude_real": len(real),
            "missed_real": sum(1 for e, (a, b) in pairs if e == "real" and not a == b == "real")}


def result(a, b):
    return "" if not (a and b) else "confirmed" if a == b == "real" else "split" if "real" in (a, b) else "rejected"


def run(calibrate):
    key, model = read_env(KEY), read_env(MODEL) or DEFAULT_MODEL
    if not key:
        sys.exit("No OpenRouter key: save one with tools/read/ui.py")
    os.makedirs(OUT, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *a: STOP.set())
    rows, c, limiter = load_rows(calibrate), Corpus(), Limiter(PER_MINUTE)
    done = collections.defaultdict(dict)   # id -> reading -> verdict, for this model
    why = {}                               # (id, reading) -> reason
    totals = collections.Counter()
    if os.path.exists(LOG):
        for l in open(LOG, encoding="utf-8"):
            x = json.loads(l)
            if x["model"] == model and x.get("verdict"):
                done[x["id"]][x["reading"]] = x["verdict"]
                why[x["id"], x["reading"]] = x.get("reason") or ""
                totals["tokens_in"] += x.get("tokens_in", 0); totals["tokens_out"] += x.get("tokens_out", 0)
                totals["cost"] += x.get("cost", 0)
    job = "calibrate" if calibrate else "check"
    p = {"job": job, "state": "running", "total": len(rows), "model": model, "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
         "recent": [], "current": ""}
    lock = threading.Lock()

    def got():
        return {i: (d.get("a"), d.get("b")) for i, d in done.items()}

    def refresh():
        g = got()
        ids = {r["id"] for r in rows}
        both = [i for i in ids if i in g and all(g[i])]
        p["done"] = len(both)
        p["flagged"] = sum(1 for i in ids if g.get(i, (None,))[0] == "real")
        p["confirmed"] = sum(1 for i in both if g[i] == ("real", "real"))
        p["tokens_in"], p["tokens_out"], p["cost_usd"] = totals["tokens_in"], totals["tokens_out"], totals["cost"]
        figs = [["Issues checked", f"{p['done']:,}"], ["Real in 1st reading", f"{p['flagged']:,}"],
                ["Real in both readings", f"{p['confirmed']:,}"]]
        if calibrate and (s := score(rows, g)):
            p["agreement"] = s
            figs += [["1st reading agrees with Claude", f"{s['a_agrees']}/{s['n']}"],
                     ["2nd reading agrees with Claude", f"{s['b_agrees']}/{s['n']}"],
                     ["Kept that Claude calls real", f"{s['kept_real']}/{s['kept']}"],
                     ["Real ones it lets go", f"{s['missed_real']}/{s['claude_real']}"]]
        figs.append(["Cost this run", f"${p['cost_usd']:.2f}"])
        p["figs"], p["unit"] = figs, "issues checked"
        write_progress(p)

    def one(r):
        if STOP.is_set():
            return
        need = [k for k in ("a", "b") if k not in done[r["id"]]]
        if not need:
            return
        m = material(c, r)
        for k in need:
            p["current"] = f"{r['act']} {r['where']} ({'1st' if k == 'a' else '2nd'} reading)"
            res = ask(key, model, (ASK_A if k == "a" else ASK_B).format(material=m, notes=NOTES), limiter)
            if res is None:
                return
            ans = res["answer"] or {}
            rec = {"id": r["id"], "reading": k, "model": model, "verdict": ans.get("verdict"),
                   "reason": ans.get("reason"), "cites": ans.get("cites"), "raw": None if ans else res["raw"],
                   "tokens_in": res["tokens_in"], "tokens_out": res["tokens_out"], "cost": res["cost"]}
            with lock:
                with open(LOG, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                if rec["verdict"]:
                    done[r["id"]][k] = rec["verdict"]
                    why[r["id"], k] = rec["reason"] or ""
                totals["tokens_in"] += rec["tokens_in"]; totals["tokens_out"] += rec["tokens_out"]
                totals["cost"] += rec["cost"]
                if k == "b" and done[r["id"]].get("a") == done[r["id"]].get("b") == "real":
                    p["recent"] = (p["recent"] + [{"act": r["act"], "para": r["where"], "kind": "confirmed",
                                                   "text": f"«{r['quote']}» → {r['points_to']}: {rec['reason'] or ''}"}])[-12:]
                refresh()

    refresh()
    try:
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            for f in [pool.submit(one, r) for r in rows]:
                f.result()
        p["state"] = "stopped" if STOP.is_set() else "done"
    except DailyCap as e:
        STOP.set()
        p["state"], p["current"] = "stopped", str(e)
    except Exception as e:
        STOP.set()
        p["state"], p["current"] = "error", repr(e)[:300]
    refresh()
    if not calibrate:
        g = got()
        with open(os.path.join(ROOT, "results", "medium-checked.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "result", "issue", "act", "where", "quote", "points_to", "lovdata",
                        "first", "first_reason", "second", "second_reason"])
            for r in rows:
                a, b = g.get(r["id"], (None, None))
                w.writerow([r["id"], result(a, b), r["claim"], r["act"], r["where"], r["quote"], r["points_to"],
                            r["lovdata"], a or "", why.get((r["id"], "a"), ""), b or "", why.get((r["id"], "b"), "")])
    print(json.dumps({k: p.get(k) for k in ("state", "done", "total", "confirmed", "agreement", "current")},
                     ensure_ascii=False))


def selftest():
    assert parse_answer('Thinking… {"verdict": "real", "reason": "x"}')["verdict"] == "real"
    assert parse_answer('{"cites": "a", "found_in_text": false, "verdict": "misread", "reason": "y"}')["verdict"] == "misread"
    assert parse_answer('{"verdict": "maybe"}') is None and parse_answer("no json") is None
    e = ET.fromstring('<article data-name="§1"><h4>§ 1. T</h4><article class="legalP">Første<ol><li data-name="a.">'
                      '<article class="listArticle">alfa<span class="footnotereference">9</span></article></li>'
                      '</ol></article></article>')
    assert text_of(e) == "§ 1. T\nFørste\na. alfa", text_of(e)
    assert split_target("lov/2005-05-20-28 §39 nr-5") == ("lov/2005-05-20-28", "§39", "nr-5", None)
    assert split_target("lov/1997-02-28-19 kap16") == ("lov/1997-02-28-19", None, None, "kap16")
    assert window("x" * 100, "", 10).endswith("…")
    s = score([{"id": "1", "expected": "real"}, {"id": "2", "expected": "misread"}, {"id": "3", "expected": "real"}],
              {"1": ("real", "real"), "2": ("real", "misread"), "3": ("real", "not_an_issue")})
    assert s == {"n": 3, "a_agrees": 2, "b_agrees": 2, "kept": 1, "kept_real": 1, "claude_real": 2, "missed_real": 1}, s
    assert [result("real", "real"), result("misread", "real"), result("misread", "not_an_issue"), result("real", None)] \
        == ["confirmed", "split", "rejected", ""]
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        run("--calibrate" in sys.argv)
