"""Local page for the AI reading run: paste the OpenRouter key, watch the run's progress.

  python3 tools/read/ui.py               # serves http://127.0.0.1:8765 and opens it
  python3 tools/read/ui.py --selftest    # checks the key file handling and the request guard

The key goes to .env (gitignored, mode 600) as OPENROUTER_API_KEY. The page only ever sees it masked.
The model goes to .env as OPENROUTER_MODEL (DEFAULT_MODEL until changed); the runner reads both from there.
Spend, limit and the free-model daily count come from OpenRouter's GET /api/v1/key, prices from GET /api/v1/models. Progress comes from out/read/progress.json, which the
reading runner (lane D, tools/read/run.py) rewrites as it goes:

  {"state": "running" | "done" | "stopped" | "error", "total": 94753, "done": 1200,
   "flagged": 40, "confirmed": 12, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0,
   "current": "lov/2005-06-17-62 §4-6", "started": "<ISO time>", "updated": "<ISO time>",
   "recent": [{"act": "...", "para": "...", "kind": "contradiction", "text": "..."}],
   "reason": "why the run stopped or ended, in plain words (or null)"}

Write it atomically (a temp file in out/read/, then os.replace onto progress.json) so a read never sees half a file.
A job may add "figs": [[label, value], …] to show its own figures and "unit" for the progress line.
Start runs the chosen job (JOBS: lane D's reading, or tools/read/check.py); Stop sends it SIGTERM.
"""
import json, os, re, secrets, subprocess, sys, time, urllib.error, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENV = os.path.join(ROOT, ".env")
PROGRESS = os.path.join(ROOT, "out", "read", "progress.json")
JOBS = {  # id -> (label, script, arguments)
    "check": ("Check the issues that need reading (two readings each)", os.path.join(ROOT, "tools", "read", "check.py"), []),
    "calibrate": ("Test the model on the issues Claude checked", os.path.join(ROOT, "tools", "read", "check.py"),
                  ["--calibrate"]),
    "read": ("Read every § (lane D)", os.path.join(ROOT, "tools", "read", "run.py"), []),
}
KEY, MODEL = "OPENROUTER_API_KEY", "OPENROUTER_MODEL"
DEFAULT_MODEL = "meta/muse-ember-1.1:free"
TOKEN = secrets.token_urlsafe(24)
state = {"proc": None, "info": None, "info_at": 0.0, "run": None, "models": None, "models_at": 0.0}


def read_env(name, path=ENV):
    try:
        for line in open(path, encoding="utf-8"):
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"') or None
    except FileNotFoundError:
        pass
    return None


def write_env(name, value, path=ENV):
    """Set, replace or (value=None) remove one line, keeping the others; the file stays owner-only."""
    try:
        lines = [l for l in open(path, encoding="utf-8").read().splitlines() if not l.startswith(name + "=")]
    except FileNotFoundError:
        lines = []
    if value:
        lines.append(f"{name}={value}")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    os.chmod(path, 0o600)


def mask(key):
    return key[:9] + "…" + key[-4:] if key and len(key) > 16 else "…"


def key_info(key):
    """OpenRouter's view of the key: label, usage, limit. Raises ValueError with a readable reason."""
    req = urllib.request.Request("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.load(r).get("data", {})
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message") or ""
        except (ValueError, AttributeError, OSError):
            why = ""
        head = "OpenRouter rejected this key" if e.code in (401, 403) else f"OpenRouter answered {e.code}"
        raise ValueError(f"{head}: {why.rstrip('.')}" if why else head)
    except (urllib.error.URLError, OSError, ValueError) as e:  # network down, TLS, dropped connection, non-JSON answer
        raise ValueError(f"Could not reach OpenRouter ({getattr(e, 'reason', e)})")
    return {k: d.get(k) for k in ("label", "usage", "usage_daily", "limit", "limit_remaining", "limit_reset",
                                  "free_model_daily_requests")}


def models():
    """OpenRouter's public model list with prices in USD per token, cached for an hour; [] when unreachable."""
    if time.time() - state["models_at"] > 3600:
        try:
            with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=15) as r:
                data = json.load(r)["data"]
            state["models"] = sorted(({"id": m["id"], "name": m.get("name", ""),
                                       "in": float(m["pricing"].get("prompt") or 0),
                                       "out": float(m["pricing"].get("completion") or 0)} for m in data),
                                     key=lambda m: m["id"])
            state["models_at"] = time.time()
        except (OSError, ValueError, KeyError):
            pass
    return state["models"] or []


def status():
    key = read_env(KEY)
    k = {"saved": bool(key), "masked": mask(key) if key else None}
    if key and time.time() - state["info_at"] > 30:  # ponytail: one cached call per 30 s, the endpoint is rate limited
        try:
            state["info"], k["error"] = key_info(key), None
        except ValueError as e:
            state["info"], k["error"] = None, str(e)
        state["info_at"] = time.time()
    if key:
        k.update(state["info"] or {})
    try:
        state["run"] = json.load(open(PROGRESS, encoding="utf-8"))
    except FileNotFoundError:
        state["run"] = None
    except ValueError:
        pass  # mid-write: keep the last good read
    run = state["run"]
    p = state["proc"]
    jobs = [{"id": j, "label": l, "ready": os.path.exists(f)} for j, (l, f, _) in JOBS.items()]
    return {"key": k, "model": read_env(MODEL) or DEFAULT_MODEL, "run": run, "jobs": jobs,
            "runner": any(j["ready"] for j in jobs), "running": bool(p and p.poll() is None)}


def allowed(headers, method, port):
    """Only this machine's page may call the API: right Host (stops DNS rebinding) and, for changes, the token."""
    if headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
        return False
    return method == "GET" or headers.get("X-Token") == TOKEN


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not allowed(self.headers, "GET", self.server.server_port):
            return self.send(403, {"error": "forbidden"})
        if self.path == "/":
            return self.send(200, PAGE.replace("__TOKEN__", TOKEN), "text/html")
        if self.path == "/api/status":
            return self.send(200, status())
        if self.path == "/api/models":
            return self.send(200, models())
        self.send(404, {"error": "not found"})

    def do_POST(self):
        try:
            self.post()
        except Exception as e:  # answer with the reason instead of dropping the connection
            self.send(500, {"error": f"The local server hit an error: {e!r}"})

    def post(self):
        if not allowed(self.headers, "POST", self.server.server_port):
            return self.send(403, {"error": "forbidden"})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/key":
            key = str(body.get("key", "")).strip()
            if not re.fullmatch(r"sk-or-[A-Za-z0-9_-]{20,}", key):
                return self.send(400, {"error": "That doesn't look like an OpenRouter key (they start with sk-or-)"})
            try:
                info = key_info(key)
            except ValueError as e:
                return self.send(400, {"error": f"{e}. Nothing was saved."})
            write_env(KEY, key)
            if not read_env(MODEL):
                write_env(MODEL, DEFAULT_MODEL)
            state["info"], state["info_at"] = info, time.time()
        elif self.path == "/api/model":
            m = str(body.get("model", "")).strip()
            known = {x["id"] for x in models()}
            if not re.fullmatch(r"[\w.:/-]+", m) or (known and m not in known):
                return self.send(400, {"error": f"OpenRouter has no model called {m!r}"})
            write_env(MODEL, m)
        elif self.path == "/api/key/remove":
            write_env(KEY, None)
            state["info"], state["info_at"] = None, 0.0
        elif self.path == "/api/run/start":
            job = JOBS.get(str(body.get("job", "")))
            if not job or not os.path.exists(job[1]):
                return self.send(400, {"error": "That job isn't built yet"})
            if not read_env(KEY):
                return self.send(400, {"error": "Save a key first"})
            if not status()["running"]:
                os.makedirs(os.path.dirname(PROGRESS), exist_ok=True)
                log = open(os.path.join(os.path.dirname(PROGRESS), "run.log"), "a")
                state["proc"] = subprocess.Popen([sys.executable, job[1], *job[2]], cwd=ROOT, stdout=log, stderr=log)
        elif self.path == "/api/run/stop":
            if state["proc"] and state["proc"].poll() is None:
                state["proc"].terminate()
        else:
            return self.send(404, {"error": "not found"})
        self.send(200, status())


PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Reading run</title>
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#131215);--ink:light-dark(#141414,#ecebe8);--soft:light-dark(#5b5753,#a9a5a0);--line:light-dark(#dedad5,#3a373c);--panel:light-dark(#f6f4f1,#1c1b1f);--red:light-dark(#9c141c,#5e0e13);--hl:#ffd84a;--bad:light-dark(#b3261e,#ff8a80)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
header{background:var(--red);color:#fff;padding:24px max(5vw,16px)}h1{margin:0;font:700 30px/1.1 Georgia,serif}
header p{margin:6px 0 0;opacity:.9}main{max-width:900px;margin:0 auto;padding:24px max(4vw,16px);display:grid;gap:24px}
section{background:var(--panel);border-radius:6px;padding:20px}h2{margin:0 0 12px;font:700 21px Georgia,serif}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
select{font:15px system-ui;min-height:44px;padding:0 10px;border:1.5px solid var(--line);border-radius:4px;background:var(--bg);color:var(--ink);flex:1 1 280px}
input{flex:1 1 280px;font:16px ui-monospace,monospace;padding:11px 12px;border:1.5px solid var(--line);border-radius:4px;background:var(--bg);color:var(--ink)}
button{font:600 15px system-ui;min-height:44px;padding:0 18px;border-radius:4px;border:1.5px solid var(--ink);background:var(--ink);color:var(--bg);cursor:pointer}
button.ghost{background:transparent;color:var(--ink)}button:disabled{opacity:.4;cursor:default}button:focus-visible,input:focus-visible{outline:3px solid var(--hl);outline-offset:2px}
.msg{min-height:1.5em;margin-top:8px;font-size:14px}.msg.bad{color:var(--bad)}
.bar{height:14px;background:var(--line);border-radius:7px;overflow:hidden;margin:10px 0 4px}.bar i{display:block;height:100%;background:var(--ink);width:0;transition:width .4s}
.bar.run i{background:var(--hl)}.small{font-size:14px;color:var(--soft)}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(9.5em,1fr));gap:14px;margin-top:14px}
.figs b{display:block;font:700 26px/1.1 Georgia,serif;white-space:nowrap}.figs span{font-size:13px;color:var(--soft)}
.chip{display:inline-block;font-size:13px;font-weight:600;padding:2px 10px;border-radius:99px;border:1.5px solid var(--ink)}
.chip.running{background:var(--hl);color:#141414;border-color:var(--hl)}.chip.done{background:var(--ink);color:var(--bg)}
ul{margin:8px 0 0;padding:0;list-style:none}li{border-top:1px solid var(--line);padding:10px 0}li b{font-weight:600}
code{overflow-wrap:anywhere}@media(prefers-reduced-motion:reduce){.bar i{transition:none}}
</style></head><body>
<header><h1>Reading run</h1><p>OpenRouter key and progress of the AI runs: checking issues, reading every §. This page runs only on this Mac.</p></header>
<main>
<section><h2>OpenRouter key</h2>
 <p id="keyline" class="small">Checking…</p>
 <div id="spend"></div>
 <form id="keyform" class="row" autocomplete="off"><input id="key" type="password" placeholder="Paste a key, sk-or-…" aria-label="OpenRouter API key" spellcheck="false">
 <button type="submit">Save and check</button><button type="button" id="remove" class="ghost">Remove</button></form>
 <div id="keymsg" class="msg"></div>
 <p class="small">Saved to <code>.env</code> in the project, which git ignores. Set a credit limit on the key at openrouter.ai: the run stops when it is spent.</p>
</section>
<section><h2>Model</h2>
 <form id="modelform" class="row" autocomplete="off"><input id="model" list="models" aria-label="OpenRouter model id" spellcheck="false" placeholder="Model id, e.g. anthropic/claude-sonnet-5.5">
 <datalist id="models"></datalist><button type="submit">Use this model</button></form>
 <div id="modelmsg" class="msg"></div>
 <p id="modelinfo" class="small"></p>
</section>
<section><h2>Progress <span id="chip" class="chip">Not started</span></h2>
 <div id="bar" class="bar"><i id="fill"></i></div><div id="barline" class="small"></div>
 <div id="figs" class="figs"></div>
 <p id="current" class="small"></p>
 <div class="row" style="margin-top:12px"><select id="job" aria-label="Which run"></select><button id="start">Start</button><button id="stop" class="ghost">Stop</button></div>
 <div id="runmsg" class="msg"></div>
</section>
<section><h2>Latest issues found</h2><ul id="recent"></ul><p id="norecent" class="small">None yet.</p></section>
</main>
<script>
{
const $=id=>document.getElementById(id), T="__TOKEN__";
const n=x=>x==null?"–":Number(x).toLocaleString("en-US");
const big=x=>x==null?"–":Intl.NumberFormat("en-US",{notation:"compact",maximumFractionDigits:1}).format(x);
const usd=x=>x==null?"–":"$"+Number(x).toFixed(2);
const el=(tag,text,cls)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e};
async function call(path,body){let r;try{r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-Token":T},body:JSON.stringify(body||{})})}catch(e){throw new Error("The page's server isn't running. In Terminal, in the project folder, run: python3 tools/read/ui.py")}const j=await r.json();if(!r.ok)throw new Error(j.error||"Failed");return j}
let MODELS={},modelShown=false,shownState=null;
const price=m=>m.in===0&&m.out===0?"free":`$${(m.in*1e6).toFixed(2)} in / $${(m.out*1e6).toFixed(2)} out per million tokens`;
function modelLine(s){const id=s.model,m=MODELS[id],f=s.key.free_model_daily_requests;
 let t=`Using ${id}${m&&m.name?` (${m.name})`:""}. `;
 if(id.endsWith(":free"))t+=`Free, but OpenRouter allows 20 requests a minute and 50 a day (1,000 a day once you have bought $10 of credits).${f?` Today: ${n(f.used)} of ${n(f.limit)} used.`:""}`;
 else if(m)t+=`${price(m)}. A full run (about 60M tokens in, 6M out: a rough guess) would cost about ${usd(m.in*60e6+m.out*6e6)}.`;
 return t}
function msg(id,text,bad){$(id).textContent=text;$(id).className="msg"+(bad?" bad":"")}
function eta(run){if(!run.started||!run.done||!run.total||run.state!=="running")return"";const s=(Date.now()-Date.parse(run.started))/1000,left=s/run.done*(run.total-run.done);
 return left<3600?` · about ${Math.ceil(left/60)} min left`:` · about ${(left/3600).toFixed(1)} h left`}
function render(s){
 const k=s.key;
 $("keyline").textContent=!k.saved?"No key saved yet.":k.error?`Saved ${k.masked}, but: ${k.error}`:`Saved ${k.masked}${k.label?" · "+k.label:""}`;
 $("keyline").className=k.error?"msg bad":"small";$("remove").disabled=!k.saved;
 const sp=$("spend");sp.replaceChildren();
 if(k.saved&&!k.error&&k.usage!=null){const lim=k.limit,pct=lim?Math.min(100,k.usage/lim*100):0;
  if(lim){const b=el("div","","bar");const i=el("i","");i.style.width=pct+"%";b.append(i);sp.append(b)}
  sp.append(el("div",`Spent ${usd(k.usage)}${lim?` of ${usd(lim)} limit (${usd(k.limit_remaining)} left${k.limit_reset?", resets "+k.limit_reset:""})`:" · no limit set on this key"}${k.usage_daily!=null?` · today ${usd(k.usage_daily)}`:""}`,"small"))}
 if(!modelShown){$("model").value=s.model;modelShown=true}
 $("modelinfo").textContent=modelLine(s);
 const run=s.run;let st=s.running?"running":run?run.state:"idle";
 if(st==="running"&&!s.running&&Date.now()-Date.parse(run.updated)>120000)st="stalled";
 $("chip").textContent={running:"Running",done:"Done",stopped:"Stopped",error:"Error",idle:"Not started",stalled:"No update for 2+ min"}[st]||st;$("chip").className="chip "+st;
 const pct=run&&run.total?run.done/run.total*100:0;$("fill").style.width=pct+"%";$("bar").className="bar"+(st==="running"?" run":"");
 $("barline").textContent=run?`${n(run.done)} of ${n(run.total)} ${run.unit||"§ read"} (${pct.toFixed(1)}%)${eta(run)}${run.model?" · "+run.model:""}`:"";
 const figs=run&&run.figs?run.figs:run?[["§ read",n(run.done)],["Issues flagged",n(run.flagged)],["Confirmed by 2nd reading",n(run.confirmed)],["Tokens in / out",`${big(run.tokens_in)} / ${big(run.tokens_out)}`],["Cost this run",usd(run.cost_usd)]]:[];
 $("figs").replaceChildren(...figs.map(([l,v])=>{const d=el("div","");d.append(el("b",v),el("span",l));return d}));
 $("current").textContent=run&&run.current?(st==="running"?"Now: ":"")+run.current:"";
 const sel=$("job");if(!sel.options.length){for(const j of s.jobs){const o=document.createElement("option");o.value=j.id;o.textContent=j.label+(j.ready?"":" (not built yet)");o.disabled=!j.ready;sel.append(o)}}
 $("start").disabled=!s.runner||!k.saved||s.running;$("stop").disabled=!s.running;
 if(run&&run.reason&&!s.running&&st!==shownState)msg("runmsg",run.reason,st==="error");shownState=st;
 const rec=(run&&run.recent)||[];$("norecent").hidden=rec.length>0;
 $("recent").replaceChildren(...rec.slice(-12).reverse().map(r=>{const li=el("li","");li.append(el("b",`${r.act||""} ${r.para||""}`),el("span",` · ${r.kind||""}`,"small"),el("div",r.text||""));return li}));
}
async function poll(){try{render(await (await fetch("/api/status",{cache:"no-store"})).json())}catch(e){msg("runmsg","Lost contact with the local server. Is ui.py still running?",true)}}
$("keyform").addEventListener("submit",async e=>{e.preventDefault();const v=$("key").value.trim();if(!v)return;msg("keymsg","Checking with OpenRouter…");
 try{render(await call("/api/key",{key:v}));$("key").value="";msg("keymsg","Saved. OpenRouter accepted the key.")}catch(err){msg("keymsg",err.message,true)}});
$("modelform").addEventListener("submit",async e=>{e.preventDefault();try{render(await call("/api/model",{model:$("model").value.trim()}));msg("modelmsg","Saved. The reading run will use this model.")}catch(err){msg("modelmsg",err.message,true)}});
fetch("/api/models").then(r=>r.json()).then(list=>{MODELS=Object.fromEntries(list.map(m=>[m.id,m]));
 $("models").replaceChildren(...list.map(m=>{const o=document.createElement("option");o.value=m.id;o.label=`${m.name} · ${price(m)}`;return o}));poll()}).catch(()=>{});
$("remove").addEventListener("click",async()=>{try{render(await call("/api/key/remove"));msg("keymsg","Key removed from .env.")}catch(err){msg("keymsg",err.message,true)}});
$("start").addEventListener("click",async()=>{try{render(await call("/api/run/start",{job:$("job").value}));msg("runmsg","Started.")}catch(err){msg("runmsg",err.message,true)}});
$("stop").addEventListener("click",async()=>{try{render(await call("/api/run/stop"));msg("runmsg","Stopping…")}catch(err){msg("runmsg",err.message,true)}});
poll();setInterval(poll,2000);
}
</script></body></html>"""


def selftest():
    import tempfile
    p = os.path.join(tempfile.mkdtemp(), ".env")
    open(p, "w").write("OTHER=1\n")
    write_env(KEY, "sk-or-v1-aaaaaaaaaaaaaaaaaaaa", p)
    write_env(KEY, "sk-or-v1-bbbbbbbbbbbbbbbbbbbb", p)
    assert read_env(KEY, p) == "sk-or-v1-bbbbbbbbbbbbbbbbbbbb" and open(p).read().count(KEY) == 1, "replace"
    assert "OTHER=1" in open(p).read() and oct(os.stat(p).st_mode & 0o777) == "0o600", "keeps lines, owner-only"
    write_env(KEY, None, p)
    assert read_env(KEY, p) is None and open(p).read() == "OTHER=1\n", "remove"
    write_env(MODEL, "a/b:free", p); write_env(KEY, "sk-or-v1-cccccccccccccccccccc", p)
    assert read_env(MODEL, p) == "a/b:free" and read_env(KEY, p).endswith("cccc"), "two settings side by side"
    assert mask("sk-or-v1-bbbbbbbbbbbbbbbbbbbb") == "sk-or-v1-…bbbb"
    assert allowed({"Host": "127.0.0.1:8765"}, "GET", 8765) and not allowed({"Host": "evil.test:8765"}, "GET", 8765)
    assert not allowed({"Host": "127.0.0.1:8765"}, "POST", 8765) and allowed({"Host": "localhost:8765", "X-Token": TOKEN}, "POST", 8765)
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    for port in range(8765, 8775):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    url = f"http://127.0.0.1:{srv.server_port}/"
    print(f"Reading run page: {url}  (Ctrl-C to stop)", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    srv.serve_forever()
