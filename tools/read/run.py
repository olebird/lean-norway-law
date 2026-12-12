"""AI reading of every § in force (lane D). tools/read/ui.py's Start runs it and Stop sends it SIGTERM.

  python3 tools/read/run.py                       # lover and sentrale forskrifter in force (about 88k §)
  READ_SCOPE=acts.txt python3 tools/read/run.py   # only what the file lists, one per line: an act id, or one §
                                                  # as act#xml_id (data/eval/items.jsonl's "key")
  READ_STAGES=regler python3 tools/read/run.py    # rules only: no first or second reading, no triage
  READ_OUT=out/read-sample python3 tools/read/run.py  # write to another folder than out/read/
  READ_PARALLEL=10 python3 tools/read/run.py      # up to 10 chunks at once (default 1); the 19-a-minute limit holds
  python3 tools/read/run.py --selftest            # offline checks: packing, quote check, resume, splitting

Reads OPENROUTER_API_KEY and OPENROUTER_MODEL from .env, and lane A's out/structure.jsonl and out/catalogue.jsonl
(made from corpus/ by tools/parse_lovdata.py if missing). Calls OpenRouter's chat completions with the prompts in
prompts/, in this order for each chunk of text:

  1. lesing.md   first reading: issues in the logic, wording and outdated families (SCHEMA 7)
  2. kontroll.md second, independent reading of each issue the first one flagged
  3. regler.md   rule extraction into the Norm kinds (SCHEMA 8)
  and at the end, when out/faults.jsonl holds reference faults from the integration owner:
  4. triage.md   keeps a reference fault only when the text relies on the missing provision

Everything goes to out/read/ (or READ_OUT). The files below are also the checkpoint: one line is appended per § (or per issue) as
soon as its request is answered, and Start skips what is already there, so Stop and Start lose at most one request.
  read.jsonl      one line per §: the first reading's issues (each with its quote checked against the text)
  confirm.jsonl   one line per flagged issue: the second reading's verdict
  rules_by_para.jsonl  one line per §: its rules
  triage.jsonl    one line per reference fault: keep or drop, with the reason
  faults.jsonl, rules.jsonl  the confirmed issues and the rules in SCHEMA 7 and 8 shape, rewritten when the run ends
  progress.json   the page's view (shape in ui.py's docstring), rewritten atomically after every request
"""
import collections, json, os, re, signal, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ui import DEFAULT_MODEL, ENV, KEY, MODEL, ROOT, key_info, read_env  # noqa: E402

OUT = os.path.join(ROOT, os.environ.get("READ_OUT") or os.path.join("out", "read"))
RULES_ONLY = os.environ.get("READ_STAGES") == "regler"
PARALLEL = max(1, min(10, int(os.environ.get("READ_PARALLEL") or 1)))  # chunks read at once
LOCK = threading.RLock()  # the rate window, the counters in R, the checkpoint files and progress.json
if os.environ.get("READ_STAGES") not in (None, "", "regler"):
    sys.exit("READ_STAGES: leave it unset for every stage, or set it to regler for rules only")
PROMPTS = os.path.join(ROOT, "prompts")
API = "https://openrouter.ai/api/v1/chat/completions"
TODAY = time.strftime("%Y-%m-%d")

# Batch sizes. Measured on this corpus: 3.1 characters per token; the model writes about 450 tokens a second; rule
# extraction writes about 0.3 tokens per character read. The free model allows 1,000 requests a day, so the request
# count, not tokens or time, sets how many days a reading takes. Most of the 1M context still goes unused, on purpose:
# - READ_CHARS: the first reading packs about 150k characters (about 50k tokens, 200 §, whole small acts together) into
#   one request. Its answer is short (most § have no issue), so input sets the size. Beyond about 50k tokens a model
#   starts to overlook things in the middle of what it reads; finding issues is the point, so quality caps it here.
# - RULE_CHARS: rule extraction writes about 25k tokens for 80k characters, about a minute of output. Longer answers
#   risk being cut off at max_tokens (then the batch is halved and asked again, costing more requests, not fewer).
# - CONFIRM_N / TRIAGE_N: items per second-reading and triage request; each item brings its § and context.
# Full corpus (88,091 §, 66M characters as rendered), measured on a 475-§ sample run on 2026-12-08: 444 first-reading,
# about 444 second-reading (about 26 issues flagged per chunk) and 888 rule requests, about 1,780 in all, plus triage.
# A request took 25 s on average, so 1,000 take about 7 hours: the daily cap, not speed, sets the pace. One request at
# a time is enough, and the first full reading takes about 2 days of free requests.
READ_CHARS, RULE_CHARS, CONFIRM_N, TRIAGE_N = 150_000, 80_000, 40, 30
PER_MINUTE = 19  # OpenRouter allows 20 requests a minute on free models; one spare for clock skew
CHECK_EVERY = 50  # re-read the daily free-request count from OpenRouter every this many requests

FAMILY = {"draftingError": "wording", "contradiction": "logic", "circularDefinition": "logic",
          "undefinedTerm": "logic", "impossibleCondition": "logic", "numbersDisagree": "logic",
          "termTwoMeanings": "logic", "deadlinePassed": "outdated", "defunctBody": "outdated",
          "oldCountyName": "outdated", "wrongReference": "reference"}
NORMS = ["plikt", "forbud", "adgang", "kompetanse", "rettighet", "unntak", "definisjon", "straff", "virkning"]
TRIAGE_KINDS = {"danglingRef", "refToRepealed", "refToFuture"}  # invalidHjemmel: a forskrift always relies on it
DEF_TITLE = re.compile(r"definisjon|begrep|ordforklaring|forklaring av|meining|tyding", re.I)
DEF_TEXT = re.compile(r"\bI (denne|dette|desse) (lov|lova|loven|forskrift|forskrifta|forskriften|kapittel|kapitlet)\w* "
                      r"(forstås|menes|betyr|tyder|meiner|er)\b", re.I)


class Stop(BaseException):  # BaseException: no retry loop's `except` may swallow it
    """Ends the run. state is "stopped" or "error"; the message is the reason the page shows."""

    def __init__(self, reason, state="stopped"):
        super().__init__(reason)
        self.state = state


class Split(Exception):
    """The batch can't be answered in one request (cut off, moderated, not JSON): ask again in halves."""


# ---------------------------------------------------------------- text

def read_scope():
    f = os.environ.get("READ_SCOPE")
    return {l.strip() for l in open(f, encoding="utf-8") if l.strip()} if f else None


def load(acts=None):
    """The § to read, in document order, and every § of their acts by (act, para) for context.

    A § is lov or sentral forskrift, in force, not an amending act, not an embedded instrument (SCHEMA 9). Its key is
    act#xml_id: (act, para) repeats in 73 acts, xml_id does not (lane A)."""
    st, cat = os.path.join(ROOT, "out", "structure.jsonl"), os.path.join(ROOT, "out", "catalogue.jsonl")
    if not os.path.exists(st):
        subprocess.run([sys.executable, os.path.join(ROOT, "tools", "parse_lovdata.py"), os.path.join(ROOT, "corpus"),
                        "--out", os.path.join(ROOT, "out")], check=True)
    catalogue = {}
    for l in open(cat, encoding="utf-8"):
        c = json.loads(l)
        if c["kind"] in ("lov", "forskrift") and not c["amending"] and (acts is None or c["id"] in acts):
            catalogue[c["id"]] = c
    paras, cur = [], None
    prefixes = tuple(f'{{"act": "{a}"' for a in catalogue)
    for l in open(st, encoding="utf-8"):
        if acts is not None and not l.startswith(prefixes):
            continue
        r = json.loads(l)
        if r["act"] not in catalogue or r["kind"] == "kapittel":
            cur = None
            continue
        if r["kind"] == "paragraf":
            cur = {"key": f'{r["act"]}#{r["xml_id"]}', "act": r["act"], "para": r["para"], "title": r["title"],
                   "status": r["status"], "rows": [r]}
            paras.append(cur)
        elif cur and r["act"] == cur["act"] and r["para"] == cur["para"]:
            cur["rows"].append(r)
    for p in paras:
        p["paths"] = {r["path"] for r in p["rows"]}
        p["text"] = render(p)
        p["plain"] = " ".join(x for r in p["rows"] for x in (r["title"], r["text"], r["tail"]) if x)
    by_para = collections.defaultdict(list)
    for p in paras:
        by_para[p["act"], p["para"]].append(p)
    todo = [p for p in paras if p["status"] == "inForce" and "/" not in p["para"]]
    return todo, by_para, catalogue


def render(p):
    """A § as the model reads it: its heading, then one line per node tagged with its SCHEMA path. A ledd's words
    after its list (tail) come after the list, where they stand in the law."""
    lines, tails = [p["para"] + (f' {p["title"]}' if p["title"] else "")], []
    for r in p["rows"]:
        while tails and not r["path"].startswith(tails[-1][0] + "/"):
            lines.append(tails.pop()[1])
        if r["text"]:
            lines.append(f'({r["path"] or "§"}) {r["text"]}')
        if r["tail"]:
            tails.append((r["path"], f'({r["path"] or "§"}, etter listen) {r["tail"]}'))
    return "\n".join(lines + [t for _, t in reversed(tails)])


def definitions(act, by_para, limit=12_000):
    """The act's definition §, for context when the act is read in parts. ponytail: a title/phrase heuristic."""
    out, n = [], 0
    for (a, _), ps in by_para.items():
        if a != act:
            continue
        for p in ps:
            if p["status"] == "inForce" and (DEF_TITLE.search(p["title"] or "") or DEF_TEXT.search(p["plain"])):
                if n + len(p["text"]) > limit:
                    return out
                out.append(p)
                n += len(p["text"])
    return out


def batch_text(items, by_para, catalogue, handle="P"):
    """Items (§) as the model reads them: an act header, then each § under a short handle (P1, P2, …), and before
    them the definitions of any act the batch shows only in part."""
    keys = {p["key"] for p in items}
    ctx, body, last = [], [], None
    for act in dict.fromkeys(p["act"] for p in items):
        extra = [d for d in definitions(act, by_para) if d["key"] not in keys]
        if extra:
            ctx.append(f"## {act} · {catalogue[act]['title']}\n" + "\n\n".join(d["text"] for d in extra))
    for i, p in enumerate(items, 1):
        if p["act"] != last:
            body.append(f"\n## {p['act']} · {catalogue[p['act']]['title']}")
            last = p["act"]
        body.append(f"### {handle}{i}\n{p['text']}")
    out = f"Dagens dato: {TODAY}.\n\n"
    if ctx:
        out += "KONTEKST (definisjoner fra de samme aktene, bare til støtte; ikke les dem for feil):\n\n" \
               + "\n\n".join(ctx) + "\n\n"
    return out + "TEKST:\n" + "\n\n".join(body)


QUOTES = str.maketrans({"«": '"', "»": '"', "“": '"', "”": '"', "„": '"', "’": "'", "‘": "'", "–": "-", "—": "-",
                        " ": " "})


def squash(s):
    return re.sub(r"\s+", " ", (s or "").translate(QUOTES)).strip().casefold()


def quote_ok(quote, plain):
    """The quote is the §'s own words: every piece between ellipses is in the text (case and quote marks aside)."""
    text = squash(plain)
    pieces = [x.strip(" .,;:\"'") for x in re.split(r"…|\.\.\.", squash(quote))]
    pieces = [x for x in pieces if x]
    return bool(pieces) and all(x in text for x in pieces)


# ---------------------------------------------------------------- OpenRouter

def obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def arr(item):
    return {"type": "array", "items": item}


S = {"type": "string"}
SCHEMAS = {
    "lesing": obj(funn=arr(obj(p=S, path=S, kind={"type": "string", "enum": list(FAMILY)}, quote=S, marker=S, note=S))),
    "kontroll": obj(vurderinger=arr(obj(id=S, verdict={"type": "string", "enum": ["confirmed", "rejected"]},
                                        reason=S))),
    "regler": obj(rules=arr(obj(p=S, path=S, norm={"type": "string", "enum": NORMS}, who=S, what=S,
                                conditions=arr(S), exceptions=arr(S), quote=S))),
    "triage": obj(vurderinger=arr(obj(id=S, keep={"type": "boolean"}, reason=S))),
}
SETTINGS = {"lesing": (48_000, "medium"), "kontroll": (32_000, "medium"), "regler": (64_000, "low"),
            "triage": (16_000, "low")}  # max_tokens (reasoning counts too) and reasoning effort per stage

R = {"key": None, "model": None, "free": False, "left": None, "sent": collections.deque(), "requests": 0,
     "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "pause_until": 0.0}


def setup():
    R["key"] = read_env(KEY, ENV)
    R["model"] = read_env(MODEL, ENV) or DEFAULT_MODEL
    R["free"] = R["model"].endswith(":free")
    if not R["key"]:
        raise Stop("No OpenRouter key saved. Paste one on the page first.", "error")
    refresh()


def refresh():
    """Today's free-model request count from OpenRouter (counts every request, failed ones too)."""
    try:
        f = key_info(R["key"]).get("free_model_daily_requests") or {}
    except ValueError as e:
        raise Stop(f"{e}.", "error")
    R["left"] = f.get("remaining")
    R["limit"] = f.get("limit")


def cap_reached():
    return Stop(f"Daily limit of free-model requests reached ({R.get('limit') or 1000} a day on this account). "
                "The reading is saved; press Start again after OpenRouter resets the count at midnight UTC.")


def pace():
    """At most PER_MINUTE requests in any 60 seconds, across threads; first wait out a 429 pause any thread set."""
    with LOCK:
        wait = R["pause_until"] - time.time()
    if wait > 0:
        time.sleep(wait)
    sent = R["sent"]
    while True:
        with LOCK:
            while sent and time.time() - sent[0] >= 60:
                sent.popleft()
            if len(sent) < PER_MINUTE:
                sent.append(time.time())
                return
            wait = 60.5 - (time.time() - sent[0])
        time.sleep(wait)


def system_prompt(stage):
    """prompts/<stage>.md with prompts/fakta.md in place of {{FAKTA}} and today's date in place of {{DATO}}."""
    text = lambda name: open(os.path.join(PROMPTS, name + ".md"), encoding="utf-8").read()
    return text(stage).replace("{{FAKTA}}", text("fakta").strip()).replace("{{DATO}}", TODAY)


def ask(stage, user):
    """One answer as parsed JSON. Waits out 429 and 402; raises Split for answers that can't come whole, Stop for the
    daily cap, a rejected key or an OpenRouter that stays unreachable."""
    max_tokens, effort = SETTINGS[stage]
    body = {"model": R["model"], "max_tokens": max_tokens, "reasoning": {"effort": effort}, "temperature": 0.2,
            "messages": [{"role": "system", "content": system_prompt(stage)}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": stage, "strict": True,
                                                                       "schema": SCHEMAS[stage]}}}
    data = json.dumps(body).encode()
    bad_json, waited = 0, 0
    for attempt in range(10):
        with LOCK:
            if R["free"]:
                if R["requests"] and R["requests"] % CHECK_EVERY == 0 or R["left"] is not None and R["left"] <= 0:
                    refresh()
                if R["left"] is not None and R["left"] <= 0:
                    raise cap_reached()
        pace()
        with LOCK:
            R["requests"] += 1
            if R["left"] is not None:
                R["left"] -= 1
        t0, retry_after = time.time(), None
        req = urllib.request.Request(API, data, {"Authorization": f"Bearer {R['key']}",
                                                 "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=900) as r:
                d = json.load(r)
            err = d.get("error")
            code, text = (int(err.get("code") or 0) if str(err.get("code") or "").isdigit() else 0,
                          json.dumps(err)[:600]) if err else (200, "")
        except urllib.error.HTTPError as e:
            code, text, retry_after = e.code, e.read().decode("utf-8", "replace")[:600], e.headers.get("Retry-After")
        except (urllib.error.URLError, OSError, ValueError) as e:  # timeout, reset, half a body
            code, text = 0, str(e)
        secs = time.time() - t0
        if code == 200:
            u = d.get("usage") or {}
            with LOCK:
                R["tokens_in"] += u.get("prompt_tokens") or 0
                R["tokens_out"] += u.get("completion_tokens") or 0
                R["cost_usd"] += float(u.get("cost") or 0)
            choice = (d.get("choices") or [{}])[0]
            fin = choice.get("finish_reason")
            reasoning = ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
            log(f"{stage} {len(user):>7} chars  in {u.get('prompt_tokens')} out {u.get('completion_tokens')} "
                f"(reasoning {reasoning})  {secs:.0f}s  {fin}")
            if fin == "error":  # the provider dropped the answer mid-way; a backend reset hits every request in flight
                with LOCK:
                    R["pause_until"] = max(R["pause_until"], time.time() + 30)
                waited += 30
                continue
            if fin == "length":
                raise Split("the answer was cut off at max_tokens")
            if fin == "content_filter":
                raise Split("the provider's moderation blocked it")
            try:
                content = re.sub(r"^```(?:json)?\s*|\s*```$", "", (choice.get("message") or {}).get("content") or "")
                return json.loads(content)
            except ValueError:
                bad_json += 1
                if bad_json > 1:
                    raise Split("the answer was not valid JSON twice")
                continue
        log(f"{stage} HTTP {code} after {secs:.0f}s: {text[:200]}")
        low = text.lower()
        if code == 429:
            if R["free"] and ("per-day" in low or "per day" in low or "daily" in low):
                refresh()  # only for the numbers on the page: the message itself says the day's cap is reached
                raise cap_reached()
            wait = float(retry_after) if (retry_after or "").replace(".", "").isdigit() else min(300, 15 * 2 ** attempt)
            with LOCK:  # every thread waits it out in pace(), not just this one
                R["pause_until"] = max(R["pause_until"], time.time() + wait)
            waited += wait
            continue
        elif code == 402:
            if attempt >= 2:
                raise Stop("OpenRouter answered 402: the key has no credit left for this model (or its credit limit "
                           "is spent). Add credit or raise the key's limit at openrouter.ai, then press Start.",
                           "error")
            wait = 60
        elif code == 401:
            raise Stop("OpenRouter rejected the key (401). Save a working key on the page.", "error")
        elif code == 403 and ("moderat" in low or "flagged" in low):
            raise Split("the provider's moderation blocked it")
        elif code in (400, 413) and ("context" in low or "too long" in low or "maximum" in low or "tokens" in low):
            raise Split("the request was too long for the model")
        elif code in (0, 408, 500, 502, 503, 504, 520, 524, 529):
            wait = min(300, 10 * 2 ** attempt)
        else:
            raise Stop(f"OpenRouter refused a request ({code}): {text[:300]}", "error")
        waited += wait
        time.sleep(wait)
    raise Stop(f"OpenRouter kept failing (last answer {code}) for {waited / 60:.0f} minutes. The reading is saved; "
               "press Start to try again.", "error")


def log(s):
    print(time.strftime("%H:%M:%S"), s, flush=True)


# ---------------------------------------------------------------- stages

def split_run(items, fn, skip):
    """fn(items) answers every item; if the batch can't be answered whole, halve it; a single item that still can't
    is recorded with skip(item, reason) so a later Start doesn't ask again."""
    try:
        return fn(items)
    except Split as e:
        if len(items) == 1:
            log(f"skipped {items[0].get('key') or items[0].get('id')}: {e}")
            return [skip(items[0], str(e))]
        h = len(items) // 2
        return split_run(items[:h], fn, skip) + split_run(items[h:], fn, skip)


def read_batch(items, by_para, catalogue):
    ans = ask("lesing", batch_text(items, by_para, catalogue))
    rows = {p["key"]: {"key": p["key"], "act": p["act"], "para": p["para"], "issues": []} for p in items}
    for f in ans.get("funn") or []:
        m = re.fullmatch(r"P(\d+)", (f.get("p") or "").strip())
        if not m or not 1 <= int(m.group(1)) <= len(items) or f.get("kind") not in FAMILY:
            continue
        p = items[int(m.group(1)) - 1]
        issues = rows[p["key"]]["issues"]
        quote = (f.get("quote") or "").strip()
        ok = quote_ok(quote, p["plain"]) and (FAMILY[f["kind"]] != "outdated" or
                                              squash(f.get("marker")) in squash(quote) and bool(f.get("marker")))
        issues.append({"id": f'{p["key"]}#{len(issues) + 1}', "path": f["path"] if f.get("path") in p["paths"] else "",
                       "kind": f["kind"], "family": FAMILY[f["kind"]], "quote": quote,
                       "marker": f.get("marker") or None, "note": f.get("note") or "", "quote_ok": ok})
    return list(rows.values())


def cited(p, by_para, limit=20_000):
    """§ of the same act that p cites ("§ 5", "§§ 3-1"), for the second reading. ponytail: first § number only."""
    out, n = [], 0
    for m in re.finditer(r"§§?\s*(\d+[a-z]?(?:\s*-\s*\d+[a-z]?)*)", p["plain"]):
        para = "§" + re.sub(r"\s+", "", m.group(1))
        for q in by_para.get((p["act"], para), []):
            if q["key"] != p["key"] and q not in out and n + len(q["text"]) <= limit:
                out.append(q)
                n += len(q["text"])
    return out


def confirm_batch(cands, by_para, catalogue, para_of):
    acts, blocks = {}, []
    for i, c in enumerate(cands, 1):
        p = para_of[c["id"].rsplit("#", 1)[0]]
        acts.setdefault(p["act"], set()).add(p["key"])
        ctx = [q["text"] for q in cited(p, by_para)]
        blocks.append(f"### K{i}\nAkt: {p['act']} · {catalogue[p['act']]['title']}\nType: {c['kind']}\n"
                      f"Sted: {p['para']} {c['path']}\nSitat: «{c['quote']}»\nPåstand: {c['note']}\n\n"
                      f"Teksten til paragrafen:\n{p['text']}"
                      + ("\n\nParagrafer i samme akt som teksten viser til:\n" + "\n\n".join(ctx) if ctx else ""))
    defs = []
    for act, keys in acts.items():
        d = [x["text"] for x in definitions(act, by_para) if x["key"] not in keys]
        if d:
            defs.append(f"## {act} · {catalogue[act]['title']}\n" + "\n\n".join(d))
    user = f"Dagens dato: {TODAY}.\n\n" + ("DEFINISJONER I AKTENE:\n\n" + "\n\n".join(defs) + "\n\n" if defs else "") \
        + "PÅSTANDER SOM SKAL KONTROLLERES:\n\n" + "\n\n".join(blocks)
    ans = ask("kontroll", user)
    got = {}
    for v in ans.get("vurderinger") or []:
        m = re.fullmatch(r"K(\d+)", (v.get("id") or "").strip())
        if m and 1 <= int(m.group(1)) <= len(cands):
            got[cands[int(m.group(1)) - 1]["id"]] = v
    if len(got) < len(cands):
        raise Split(f"the answer judged {len(got)} of {len(cands)} issues")
    return [{"id": c["id"], "verdict": got[c["id"]]["verdict"], "reason": got[c["id"]].get("reason") or ""}
            for c in cands]


def rules_batch(items, by_para, catalogue):
    ans = ask("regler", batch_text(items, by_para, catalogue))
    rows = {p["key"]: {"key": p["key"], "act": p["act"], "para": p["para"], "rules": []} for p in items}
    for r in ans.get("rules") or []:
        m = re.fullmatch(r"P(\d+)", (r.get("p") or "").strip())
        if not m or not 1 <= int(m.group(1)) <= len(items) or r.get("norm") not in NORMS:
            continue
        p = items[int(m.group(1)) - 1]
        rows[p["key"]]["rules"].append({"path": r["path"] if r.get("path") in p["paths"] else "", "norm": r["norm"],
                                        "who": r.get("who") or None, "what": r.get("what") or "",
                                        "conditions": r.get("conditions") or [], "exceptions": r.get("exceptions") or [],
                                        "quote": (r.get("quote") or "").strip()})
    return list(rows.values())


def triage_batch(faults, by_para, catalogue):
    blocks = []
    for i, f in enumerate(faults, 1):
        ps = by_para.get((f["act"], f["para"]), [])
        t = f["evidence"].get("target") or {}
        where = " ".join(x for x in (t.get("act"), t.get("para"), t.get("path")) if x)
        blocks.append(f"### T{i}\nAkt: {f['act']} · {catalogue.get(f['act'], {}).get('title', '')}\n"
                      f"Henvisning: «{f['quote']}» peker på {where or 'ukjent sted'}, som er "
                      f"{OUTCOME_NO.get(f['evidence'].get('outcome'), f['evidence'].get('outcome'))}.\n\n"
                      f"Teksten til paragrafen:\n" + "\n\n".join(p["text"] for p in ps))
    ans = ask("triage", f"Dagens dato: {TODAY}.\n\nHENVISNINGER SOM SKAL VURDERES:\n\n" + "\n\n".join(blocks))
    got = {}
    for v in ans.get("vurderinger") or []:
        m = re.fullmatch(r"T(\d+)", (v.get("id") or "").strip())
        if m and 1 <= int(m.group(1)) <= len(faults):
            got[faults[int(m.group(1)) - 1]["id"]] = v
    if len(got) < len(faults):
        raise Split(f"the answer judged {len(got)} of {len(faults)} references")
    return [{"id": f["id"], "keep": bool(got[f["id"]]["keep"]), "reason": got[f["id"]].get("reason") or ""}
            for f in faults]


OUTCOME_NO = {"missingPara": "en paragraf som ikke finnes", "missingSub": "et ledd, nummer eller en bokstav som ikke "
              "finnes", "missingUnit": "et kapittel eller en del som ikke finnes", "absent": "en paragraf som ikke "
              "lenger står i loven (opphevet)", "repealed": "opphevet", "future": "ikke trådt i kraft ennå"}


# ---------------------------------------------------------------- checkpoint and progress

def lines(path):
    """The rows of a JSONL checkpoint; a last line cut off by a stop is ignored (its request is simply asked again)."""
    out = []
    try:
        for l in open(path, encoding="utf-8"):
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
    except FileNotFoundError:
        pass
    return out


def append(path, rows):
    with open(path, "a", encoding="utf-8") as f:
        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def write_atomic(path, text):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


P = {}


def progress(**kw):
    with LOCK:
        _progress(**kw)


def _progress(**kw):
    P.update(kw, tokens_in=R["tokens_in"], tokens_out=R["tokens_out"], cost_usd=round(R["cost_usd"], 4),
             requests_left_today=R["left"], updated=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    write_atomic(os.path.join(OUT, "progress.json"), json.dumps(P, ensure_ascii=False, indent=1))


def export(read, verdicts, rules):
    """Confirmed issues as SCHEMA 7 rows (basis reading) and rules as SCHEMA 8 rows."""
    faults = []
    for row in read.values():
        for c in row["issues"]:
            v = verdicts.get(c["id"])
            if c["quote_ok"] and v and v["verdict"] == "confirmed":
                faults.append({"id": f"R{len(faults) + 1:06d}", "family": c["family"], "kind": c["kind"],
                               "basis": "reading", "act": row["act"], "para": row["para"], "path": c["path"],
                               "quote": c["quote"], "evidence": {"marker": c["marker"]} if c["family"] == "outdated"
                               else {}, "note": f"{c['note']} Andre lesing: {v['reason']}".strip()})
    if not RULES_ONLY:
        write_atomic(os.path.join(OUT, "faults.jsonl"),
                     "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in faults))
    write_atomic(os.path.join(OUT, "rules.jsonl"), "".join(
        json.dumps({"act": row["act"], "para": row["para"], **r}, ensure_ascii=False) + "\n"
        for row in rules.values() for r in row["rules"]))
    return len(faults)


def main():
    os.makedirs(OUT, exist_ok=True)
    def on_term(*_):  # raising here also breaks out of a request in flight; that request is asked again on Start
        raise Stop("Stopped from the page. The reading is saved; Start goes on from here.")
    signal.signal(signal.SIGTERM, on_term)
    try:
        old = json.load(open(os.path.join(OUT, "progress.json"), encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        old = {}
    files = {k: os.path.join(OUT, k + ".jsonl") for k in ("read", "confirm", "rules_by_para", "triage")}
    read = {r["key"]: r for r in lines(files["read"])}
    verdicts = {r["id"]: r for r in lines(files["confirm"])}
    rules = {r["key"]: r for r in lines(files["rules_by_para"])}
    R.update(tokens_in=old.get("tokens_in") or 0, tokens_out=old.get("tokens_out") or 0,
             cost_usd=old.get("cost_usd") or 0.0)
    recent = old.get("recent") or []
    P.update(state="running", total=0, done=0, flagged=0, confirmed=0, current="Loading the text",
             started=old.get("started") if old.get("state") in ("running", "stopped", "error") else None,
             recent=recent, reason=None)
    P["started"] = P["started"] or time.strftime("%Y-%m-%dT%H:%M:%S%z")
    progress()
    try:
        setup()
        scope = read_scope()
        todo, by_para, catalogue = load(scope and {s.split("#")[0] for s in scope})
        if scope:  # a line is a whole act or one § (act#xml_id)
            todo = [p for p in todo if p["act"] in scope or p["key"] in scope]
        para_of = {p["key"]: p for p in todo}

        def finished(p):
            return p["key"] in rules and (RULES_ONLY or p["key"] in read and all(
                c["id"] in verdicts for c in read[p["key"]]["issues"] if c["quote_ok"]))

        def counts():
            fl = [c for r in read.values() if r["key"] in para_of for c in r["issues"] if c["quote_ok"]]
            return dict(total=len(todo), done=sum(map(finished, todo)), flagged=len(fl),
                        confirmed=sum(1 for c in fl if verdicts.get(c["id"], {}).get("verdict") == "confirmed"))

        def tick(**kw):
            with LOCK:
                progress(**counts(), **kw)

        def save(path, d, key, row):
            with LOCK:
                d[key] = row
                append(path, [row])

        def do_chunk(chunk):
            nonlocal recent
            where = f"{chunk[0]['act']} {chunk[0]['para']} … {chunk[-1]['act']} {chunk[-1]['para']}"
            new = [] if RULES_ONLY else [p for p in chunk if p["key"] not in read]
            if new:
                progress(current=f"{where} (first reading, {len(new)} §)")
                for row in split_run(new, lambda b: read_batch(b, by_para, catalogue),
                                     lambda p, why: {"key": p["key"], "act": p["act"], "para": p["para"],
                                                     "issues": [], "skipped": why}):
                    save(files["read"], read, row["key"], row)
                tick()
            cands = [] if RULES_ONLY else [c for p in chunk for c in read[p["key"]]["issues"]
                                           if c["quote_ok"] and c["id"] not in verdicts]
            for i in range(0, len(cands), CONFIRM_N):
                progress(current=f"{where} (second reading, {len(cands[i:i + CONFIRM_N])} issues)")
                for v in split_run(cands[i:i + CONFIRM_N], lambda b: confirm_batch(b, by_para, catalogue, para_of),
                                   lambda c, why: {"id": c["id"], "verdict": "skipped", "reason": why}):
                    save(files["confirm"], verdicts, v["id"], v)
                    c = next(x for x in cands if x["id"] == v["id"])
                    if v["verdict"] == "confirmed":
                        p = para_of[c["id"].rsplit("#", 1)[0]]
                        with LOCK:
                            recent = (recent + [{"act": p["act"], "para": p["para"], "kind": c["kind"],
                                                 "text": f"«{c['quote']}» {c['note']}"}])[-20:]
                tick(recent=recent)
            for piece in pack([p for p in chunk if p["key"] not in rules], RULE_CHARS):
                progress(current=f"{where} (rules, {len(piece)} §)")
                for row in split_run(piece, lambda b: rules_batch(b, by_para, catalogue),
                                     lambda p, why: {"key": p["key"], "act": p["act"], "para": p["para"],
                                                     "rules": [], "skipped": why}):
                    save(files["rules_by_para"], rules, row["key"], row)
                tick()

        tick()
        # after a stop: full chunks again. Rules only: one job per rule batch, so READ_PARALLEL fills every thread
        run_all(list(pack([p for p in todo if not finished(p)], RULE_CHARS if RULES_ONLY else READ_CHARS)), do_chunk)
        if not RULES_ONLY:
            triage(files["triage"], by_para, catalogue)
        with LOCK:
            n = export(read, verdicts, rules)
        where = os.path.relpath(OUT, ROOT)
        progress(state="done", current=None, reason=f"Finished. {sum(len(r['rules']) for r in rules.values())} rules "
                 f"are in {where}/rules.jsonl." if RULES_ONLY else f"Finished. {n} confirmed issues are in {where}/faults.jsonl.")
    except Stop as e:
        progress(state=e.state, current=None, reason=str(e))
        log(f"{e.state}: {e}")
        try:
            with LOCK:
                export(read, verdicts, rules)
        except Stop:
            pass
    except Exception as e:  # a bug: say so on the page instead of dying silently
        progress(state="error", current=None, reason=f"The runner crashed: {e!r}. Details in out/read/run.log.")
        raise


def triage(path, by_para, catalogue):
    src = os.path.join(ROOT, "out", "faults.jsonl")
    done = {r["id"] for r in lines(path)}
    todo = [f for f in lines(src) if f.get("family") == "reference" and f.get("kind") in TRIAGE_KINDS
            and f.get("basis") != "reading" and f["id"] not in done and (f["act"], f["para"]) in by_para]
    for i in range(0, len(todo), TRIAGE_N):
        progress(current=f"triage of reference faults ({i} of {len(todo)})")
        append(path, split_run(todo[i:i + TRIAGE_N], lambda b: triage_batch(b, by_para, catalogue),
                               lambda f, why: {"id": f["id"], "keep": True, "reason": f"not triaged: {why}"}))


def run_all(jobs, fn, n=None):
    """fn(job) for each job, n at a time. The threads are daemons, so a stop never waits for a request in flight;
    the first Stop (or crash) is raised here once the jobs already running are done."""
    n = n or PARALLEL
    if n == 1:
        for j in jobs:
            fn(j)
        return
    todo, errors = collections.deque(jobs), []

    def work():
        while not errors:
            with LOCK:
                if not todo:
                    return
                j = todo.popleft()
            try:
                fn(j)
            except BaseException as e:  # Stop is a BaseException
                errors.append(e)
    threads = [threading.Thread(target=work, daemon=True) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        while t.is_alive():
            t.join(0.5)  # short joins keep the main thread free to take SIGTERM's Stop
    if errors:
        raise errors[0]


def pack(items, limit):
    batch, size = [], 0
    for p in items:
        if batch and size + len(p["text"]) > limit:
            yield batch
            batch, size = [], 0
        batch.append(p)
        size += len(p["text"])
    if batch:
        yield batch


def selftest():
    ps = [{"text": "x" * n, "key": str(i)} for i, n in enumerate([40, 40, 40, 200, 10])]
    assert [len(b) for b in pack(ps, 100)] == [2, 1, 1, 1], "pack: never over the limit unless one item is"
    plain = "Fylkesmannen kan gi dispensasjon «etter søknad» – jf. § 3."
    assert quote_ok("fylkesmannen kan gi", plain) and quote_ok('"etter søknad" - jf.', plain)
    assert quote_ok("Fylkesmannen kan … jf. § 3", plain) and not quote_ok("Statsforvalteren kan", plain)
    assert not quote_ok(" … ", plain)
    d = tempfile.mkdtemp()
    open(os.path.join(d, "x.jsonl"), "w").write('{"a": 1}\n{"a": 2}\n{"a": ')
    assert lines(os.path.join(d, "x.jsonl")) == [{"a": 1}, {"a": 2}], "a cut-off last line is ignored"
    calls = []

    def fn(b):
        calls.append(len(b))
        if len(b) > 1 or b[0]["key"] == "3":
            raise Split("too long")
        return [b[0]["key"]]
    out = split_run(ps[:4], fn, lambda p, why: "skip " + p["key"])
    assert out == ["0", "1", "2", "skip 3"] and calls == [4, 2, 1, 1, 2, 1, 1], (out, calls)
    t = {"act": "lov/x", "para": "§1", "title": "Formål", "rows": [
        {"kind": "paragraf", "path": "", "title": "Formål", "text": None, "tail": None},
        {"kind": "ledd", "path": "ledd-1", "title": None, "text": "Loven skal", "tail": "og mer."},
        {"kind": "bokstav", "path": "ledd-1/bokstav-a", "title": None, "text": "fremme", "tail": None}]}
    assert render(t) == "§1 Formål\n(ledd-1) Loven skal\n(ledd-1/bokstav-a) fremme\n(ledd-1, etter listen) og mer."
    for stage in SCHEMAS:
        assert "{{" not in system_prompt(stage) and TODAY in system_prompt(stage), stage
    limits_selftest()
    rules_only_selftest()
    parallel_selftest()
    print("selftest ok")


def limits_selftest():
    """ask() against a fake OpenRouter: waits out a per-minute 429, stops at the daily cap and on lasting 402."""
    import io
    replies, slept = [], []

    def fake_urlopen(req, timeout):
        code, body = replies.pop(0)
        if code != 200:
            raise urllib.error.HTTPError(API, code, "x", {}, io.BytesIO(body.encode()))
        fin = "error" if body == "<dropped>" else "stop"
        return io.BytesIO(json.dumps({"choices": [{"finish_reason": fin, "message": {"content": body}}],
                                      "usage": {"prompt_tokens": 1, "completion_tokens": 1}}).encode())
    saved = urllib.request.urlopen, time.sleep, globals()["refresh"]
    urllib.request.urlopen, time.sleep, globals()["refresh"] = fake_urlopen, slept.append, lambda: None
    R.update(key="k", model="m:free", free=True, left=500, requests=1, sent=collections.deque())

    def outcome(*rs):
        replies[:] = list(rs)
        try:
            return ask("lesing", "x")
        except (Stop, Split) as e:
            return e
    try:
        assert outcome((429, "Rate limit exceeded: per minute"), (200, '{"funn": []}')) == {"funn": []}
        assert len(slept) == 1 and 14 < slept[0] <= 15 and R["pause_until"] > 0, slept  # waited in pace()
        R["pause_until"] = 0.0
        slept.clear()
        assert outcome((200, "<dropped>"), (200, "<dropped>"), (200, '{"funn": []}')) == {"funn": []}, \
            "a dropped answer is asked again, never split"
        assert len(slept) == 2, slept
        R["pause_until"] = 0.0
        e = outcome((402, "no credit"), (402, "no credit"), (402, "no credit"))
        assert isinstance(e, Stop) and e.state == "error" and "402" in str(e), e
        e = outcome((429, '{"error": {"message": "Rate limit exceeded: free-models-per-day"}}'))
        assert isinstance(e, Stop) and e.state == "stopped" and "Daily limit" in str(e), e
        R["left"] = 0
        assert isinstance(outcome(), Stop), "no request is sent once the day's count is used up"
        R["left"] = 500
        assert isinstance(outcome((200, "not json"), (200, "still not")), Split)
        assert isinstance(outcome((403, "flagged by moderation")), Split)
    finally:
        urllib.request.urlopen, time.sleep, globals()["refresh"] = saved



def rules_only_selftest():
    """READ_STAGES=regler with a READ_SCOPE line naming one §: only that § is sent, and only to regler."""
    global OUT, RULES_ONLY
    ps = [{"key": f"lov/x#p{i}", "act": "lov/x", "para": f"§{i}", "title": "Plikt", "status": "inForce",
           "paths": {"ledd-1"}, "text": f"§{i} Plikt\n(ledd-1) Kommunen skal gjøre {i}.",
           "plain": f"Plikt Kommunen skal gjøre {i}."} for i in (1, 2)]
    asked = []
    rule = {"p": "P1", "path": "ledd-1", "norm": "plikt", "who": "kommunen", "what": "gjøre 2", "conditions": [],
            "exceptions": [], "quote": "Kommunen skal gjøre 2."}
    fake = {"setup": lambda: None, "load": lambda acts=None: (ps, {("lov/x", p["para"]): [p] for p in ps},
                                                              {"lov/x": {"title": "Testloven"}}),
            "ask": lambda stage, user: asked.append((stage, user)) or {"rules": [rule]}}
    saved = {k: globals()[k] for k in fake} | {"OUT": OUT, "RULES_ONLY": RULES_ONLY}
    d = tempfile.mkdtemp()
    open(os.path.join(d, "scope.txt"), "w").write("lov/x#p2\n")
    env = os.environ.get("READ_SCOPE")
    os.environ["READ_SCOPE"] = os.path.join(d, "scope.txt")
    globals().update(fake, OUT=d, RULES_ONLY=True)
    try:
        main()
    finally:
        globals().update(saved)
        os.environ.pop("READ_SCOPE") if env is None else os.environ.update(READ_SCOPE=env)
    assert [a for a, _ in asked] == ["regler"] and "§2" in asked[0][1] and "§1" not in asked[0][1], asked
    assert [r["key"] for r in lines(os.path.join(d, "rules_by_para.jsonl"))] == ["lov/x#p2"]
    assert not os.path.exists(os.path.join(d, "read.jsonl")) and not os.path.exists(os.path.join(d, "faults.jsonl"))
    assert json.load(open(os.path.join(d, "progress.json")))["state"] == "done"
    assert len(lines(os.path.join(d, "rules.jsonl"))) == 1



def parallel_selftest():
    """READ_PARALLEL: 12 § as 12 chunks on 4 threads; each § is written exactly once, and a restart asks nothing."""
    global OUT, RULES_ONLY, PARALLEL, RULE_CHARS
    ps = [{"key": f"lov/x#p{i}", "act": "lov/x", "para": f"§{i}", "title": "Plikt", "status": "inForce",
           "paths": {"ledd-1"}, "text": f"§{i} Plikt\n(ledd-1) Kommunen skal gjøre {i}.",
           "plain": f"Plikt Kommunen skal gjøre {i}."} for i in range(12)]
    asked = []

    def fake_ask(stage, user):
        asked.append(stage)
        time.sleep(0.01)  # let the threads overlap
        return {"rules": [{"p": "P1", "path": "ledd-1", "norm": "plikt", "who": "kommunen", "what": "gjøre",
                           "conditions": [], "exceptions": [], "quote": "Kommunen skal gjøre"}]}
    fake = {"setup": lambda: None, "ask": fake_ask,
            "load": lambda acts=None: (ps, {("lov/x", p["para"]): [p] for p in ps}, {"lov/x": {"title": "Testloven"}})}
    saved = {k: globals()[k] for k in fake} | {"OUT": OUT, "RULES_ONLY": RULES_ONLY, "PARALLEL": PARALLEL,
                                               "RULE_CHARS": RULE_CHARS}
    d = tempfile.mkdtemp()
    env = os.environ.pop("READ_SCOPE", None)
    globals().update(fake, OUT=d, RULES_ONLY=True, PARALLEL=4, RULE_CHARS=10)
    try:
        main()
        first = len(asked)
        main()
    finally:
        globals().update(saved)
        if env is not None:
            os.environ["READ_SCOPE"] = env
    keys = [r["key"] for r in lines(os.path.join(d, "rules_by_para.jsonl"))]
    assert sorted(keys) == sorted(p["key"] for p in ps) and first == 12 and len(asked) == 12, (keys, asked)


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else main())
