#!/usr/bin/env python3
"""Lane C's done check: the generated Lean builds, planted errors fail it, and nothing is assumed.

    python3 tests/lean/check.py

1. `lake build` must pass. The committed generated modules (NoLaw/S, R, F) come from the fixtures and the hand-made
   rows in this folder:
       python3 tools/gen_lean.py --structure fixtures/expected/*.structure.jsonl tests/lean/structure.jsonl \
           --catalogue tests/lean/catalogue.jsonl --refs tests/lean/refs.jsonl --faults tests/lean/faults.jsonl \
           --rules tests/lean/rules.jsonl --formal tests/lean/formal.jsonl --merges tests/lean/merges.jsonl
2. NoLaw/ has no `sorry`, no `native_decide` and no axiom declaration, and `#print axioms` on every theorem shows only
   Lean's standard axioms (propext, Quot.sound, Classical.choice).
3. Mutants: each changes one input row (or one line of the generated Lean). It is generated into a scratch folder,
   assembled into one file and compiled with `lake env lean` against the built kernel. Every mutant must fail with a
   Lean error (a crash or a timeout counts as not failing); the unchanged control must build. One more mutant,
   `build-dangling`, is generated in place and must fail a real `lake build`; the committed modules are written back
   afterwards.

The rows here: `structure.jsonl` is a made-up act (lov/2099-12-31-1) with numbering faults, nodes below an elided and a
repealed ledd, a paragraf not yet in force, § 5 skipped, and two § 2 (the first repealed, only the second with a
ledd 2), so that a place is shared by two rows as in 73 acts of the corpus, and a section of §§ labelled "§7" (a
kapittel row); and a second made-up act, lov/2099-12-31-2, with a § in force. `catalogue.jsonl` is lane A's row for
valutalova, which drops its repealed paragrafs, and a made-up row saying lov/2099-12-31-2 is not in force yet. In `refs.jsonl` the field `test` says which rows are real references
read from the fixtures and which are made up. `faults.jsonl` and `rules.jsonl` are made up (`test` says what each rule
row checks); the mutants are generated with parts of 3 nodes, so a paragraf's rule coverage comes in parts.
`formal.jsonl` and `merges.jsonl` are made-up rules in formal form for Plan K (SCHEMA.md 9), with a clash of each kind,
a permission against a ban, the same rule twice, and pairs that must not be found (`test` says which).
"""
import copy, json, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
STRUCTURE = sorted(str(p) for p in (ROOT / "fixtures/expected").glob("*.structure.jsonl") if not p.name.startswith("._")) + [
    str(HERE / "structure.jsonl")]
SCRATCH = ROOT / ".lake"   # beside the build, not on the system disk
CANON = ["--structure", *STRUCTURE, "--catalogue", str(HERE / "catalogue.jsonl"), "--refs", str(HERE / "refs.jsonl"),
         "--faults", str(HERE / "faults.jsonl"), "--rules", str(HERE / "rules.jsonl"),
         "--formal", str(HERE / "formal.jsonl"), "--merges", str(HERE / "merges.jsonl")]
TIMEOUT = 300
STD_AXIOMS = {"propext", "Quot.sound", "Classical.choice"}
P, SF, DORA, AMD, A = "lov/1988-05-06-22", "forskrift/2014-07-01-1019", "lov/2025-05-27-18", "lov/2010-12-17-84", "lov/2099-12-31-1"
fails = []


def report(name, ok, what, err=""):
    print(("PASS " if ok else "FAIL ") + f"{name}: {what}" + (f"  [{err[:150]}]" if err else ""), flush=True)
    if not ok:
        fails.append(name)


def load(p):
    return [json.loads(ln) for ln in open(p, encoding="utf-8") if ln.strip()]


def lean_files(d):
    return sorted(p for p in d.rglob("*.lean") if not p.name.startswith("._"))


def lean(text, tmp):
    f = Path(tmp) / "Mutant.lean"
    f.write_text(text, encoding="utf-8")
    try:
        r = subprocess.run(["lake", "env", "lean", str(f)], cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return False, "", f"timeout after {TIMEOUT}s"
    out = r.stdout + r.stderr
    return r.returncode == 0, out, next((ln for ln in out.splitlines() if "error" in ln), "").replace(str(f), "")


def dump(d, rows_by_name):
    for name, rs in rows_by_name.items():
        (d / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8")
    return ["--structure", str(d / "s.jsonl"), "--catalogue", str(d / "c.jsonl"), "--refs", str(d / "r.jsonl"),
            "--faults", str(d / "f.jsonl"), "--rules", str(d / "n.jsonl")]


def gen(args, out):
    subprocess.run([sys.executable, str(ROOT / "tools/gen_lean.py"), *args, "--out", str(out)], check=True,
                   capture_output=True)


def generate(struct, cat, refs, faults, tmp, rules=None, formal=None):
    """Generate from the given rows into a fresh scratch folder; return the modules assembled into one file."""
    d = Path(tempfile.mkdtemp(dir=tmp))
    extra = ["--formal", str(d / "d.jsonl"), "--merges", str(HERE / "merges.jsonl")] if formal is not None else []
    if formal is not None:
        (d / "d.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in formal), encoding="utf-8")
    gen(dump(d, {"s.jsonl": struct, "c.jsonl": cat, "r.jsonl": refs, "f.jsonl": faults,
                 "n.jsonl": N0 if rules is None else rules}) + ["--part-nodes", "3"] + extra, d)
    nl = d / "NoLaw"
    files = [p for p in lean_files(nl / "S") if p.parent != nl / "S"] + [p for p in lean_files(nl / "S") if p.parent == nl / "S"]
    files += lean_files(nl / "R") + lean_files(nl / "F") + lean_files(nl / "N") + lean_files(nl / "D")
    return "import NoLaw.Kernel\n" + "\n".join(re.sub(r"^import .*$", "", p.read_text(encoding="utf-8"), flags=re.M) for p in files)


def main():
    SCRATCH.mkdir(exist_ok=True)
    r = subprocess.run(["lake", "build"], cwd=ROOT, capture_output=True, text=True)
    report("lake-build", r.returncode == 0, "`lake build` of the kernel and the committed generated modules",
           "" if r.returncode == 0 else (r.stdout + r.stderr)[-300:])
    # ---- 2. nothing assumed
    src = [ROOT / "NoLaw.lean"] + lean_files(ROOT / "NoLaw")
    bad = [f"{p.relative_to(ROOT)}:{i + 1}" for p in src for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines())
           if re.search(r"\bsorry\b|native_decide|^\s*(private\s+|protected\s+)?axiom\b", ln)]
    report("grep", not bad, "no sorry, native_decide or axiom declarations in NoLaw/", ", ".join(bad))
    names = []
    for p in src:
        stack = []
        for ln in p.read_text(encoding="utf-8").splitlines():
            if m := re.match(r"namespace (\S+)", ln):
                stack.append(m.group(1))
            elif re.match(r"end \S+", ln) and stack:
                stack.pop()
            elif m := re.match(r"theorem (\S+)", ln):
                names.append(".".join(stack + [m.group(1)]))
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        ok, out, err = lean("import NoLaw\n" + "".join(f"#print axioms {n}\n" for n in names), tmp)
    used = set()
    for m in re.finditer(r"depends on axioms: \[([^\]]*)\]", out):
        used |= {x.strip() for x in m.group(1).split(",")}
    report("axioms", ok and len(re.findall(r"depends on axioms|does not depend on any axioms", out)) == len(names)
           and used <= STD_AXIOMS, f"{len(names)} theorems use only {sorted(used)}", err)
    # ---- 3. mutants
    S0 = [r for p in STRUCTURE for r in load(p)]
    C0, R0, F0 = load(HERE / "catalogue.jsonl"), load(HERE / "refs.jsonl"), load(HERE / "faults.jsonl")
    global N0
    N0 = load(HERE / "rules.jsonl")

    def ref(o, i=0):
        return [k for k, r in enumerate(R0) if r["outcome"] == o][i]

    def fault(fid):
        return next(k for k, f in enumerate(F0) if f["id"] == fid)

    def T(act, para, path=""):
        return {"act": act, "para": para, "path": path, "punktum": None}

    M = [
        ("ok-missing-para", "an `ok` reference to § 99, which the act does not have",
         lambda s, r, f: r[ref("ok")]["target"].update(para="§99")),
        ("ok-repealed", "an `ok` reference to § 3b, which is repealed",
         lambda s, r, f: r[ref("ok")]["target"].update(T(P, "§3b"))),
        ("ok-missing-sub", "an `ok` reference to § 3 ninth ledd, which does not exist",
         lambda s, r, f: r[ref("ok")]["target"].update(path="ledd-9")),
        ("ok-future", "an `ok` reference to § 12-17, not yet in force",
         lambda s, r, f: r[ref("ok")]["target"].update(T(AMD, "§12-17"))),
        ("ok-missing-act", "an `ok` reference to an act not in the structure",
         lambda s, r, f: r[ref("ok")]["target"].update(T("lov/1900-01-01-1", "§1"))),
        ("ok-missing-source", "an `ok` reference made from § 99, which does not exist",
         lambda s, r, f: r[ref("ok")]["from"].update(para="§99")),
        ("ok-status-flip", "the structure changed: the ledd an `ok` reference lands on marked repealed",
         lambda s, r, f: next(x for x in s if x["act"] == P and x["para"] == "§3" and x["path"] == "ledd-3").update(status="repealed")),
        ("miss-para-exists", "a `missingPara` outcome claimed on § 3, which exists",
         lambda s, r, f: r[ref("missingPara")]["target"].update(para="§3")),
        ("miss-absent-keeps", "an `absent` outcome claimed in an act that keeps its repealed paragrafs",
         lambda s, r, f: r[ref("absent")]["target"].update(T(P, "§9"))),
        ("miss-repealed-live", "a `repealed` outcome claimed on § 6, which is in force",
         lambda s, r, f: r[ref("repealed")]["target"].update(para="§6")),
        ("miss-repealed-shared", "a `repealed` outcome claimed on § 2: the first § 2 is repealed, the second in force",
         lambda s, r, f: r[ref("repealed")]["target"].update(T(A, "§2"))),
        ("miss-sub-shared", "a `missingSub` outcome claimed on § 2 ledd 2: the first § 2 lacks it, the second has it",
         lambda s, r, f: r[ref("missingSub")]["target"].update(T(A, "§2", "ledd-2"))),
        ("miss-absent-uncatalogued", "an `absent` outcome where the catalogue does not say the act drops paragrafs",
         lambda s, r, f: None),   # valutalova's catalogue row is dropped below
        ("miss-future-in-force", "a `future` outcome claimed on a § in force of an act the catalogue does not mark future",
         lambda s, r, f: None),   # the act's catalogue row is dropped below
        ("fault-para-exists", "a `missingPara` fault claimed on § 3, which exists",
         lambda s, r, f: f[fault("T0001")]["evidence"]["target"].update(para="§3")),
        ("fault-kind", "a repealed target claimed as `refToFuture`",
         lambda s, r, f: f[fault("T0002")].update(kind="refToFuture")),
        ("fault-basis", "a proved fault relabelled `mechanical`: the count of proved faults is off by one",
         lambda s, r, f: f[fault("T0002")].update(basis="mechanical")),
        ("fault-numerator", "`numeratorMismatch` claimed on a ledd whose number is its position",
         lambda s, r, f: f[fault("T0007")].update(path="ledd-1")),
        ("fault-duplicate", "`duplicateDesignation` claimed on a bokstav that occurs once",
         lambda s, r, f: f[fault("T0008")].update(path="ledd-2/bokstav-c")),
        ("fault-gap", "`skippedDesignation` claimed for a bokstav that is there",
         lambda s, r, f: f[fault("T0010")]["evidence"].update(skipped="ledd-2/bokstav-a")),
        ("fault-gap-para", "`skippedDesignation` claimed for a paragraf that is there",
         lambda s, r, f: f[fault("T0014")]["evidence"].update(skipped="§3")),
        ("fault-mentions", "a `defunctBody` whose words do not carry the marker",
         lambda s, r, f: f[fault("T0011")].update(quote="melding til Helsedirektoratet")),
    ]
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        control = generate(S0, C0, R0, F0, tmp)
        ok, _, err = lean(control, tmp)
        report("control", ok, "the unchanged rows generate modules that build", err)
        for name, what, change in M:
            s, c, r, f = copy.deepcopy(S0), copy.deepcopy(C0), copy.deepcopy(R0), copy.deepcopy(F0)
            change(s, r, f)
            if name == "miss-absent-uncatalogued":
                c = [x for x in c if not x["drops_repealed"]]
            if name == "miss-future-in-force":
                c = [x for x in c if x["status"] != "future"]
            ok, _, err = lean(generate(s, c, r, f, tmp), tmp)
            report(name, not ok and "error" in err, what, err)
        # the indexes: drop DORA's last paragraf (§ 6) from its list and claim § 6 is missing
        act = re.search(r"noncomputable def «lov/2025-05-27-18»\.act : Act := .*", control).group(0)
        claim = ("\nopen NoLaw in\ntheorem claim : (Evidence.noPara NoLaw.S.lov_2025.cat 0 \"lov/2025-05-27-18\" \"§6\").check = true"
                 " := by decide +kernel\n")
        dropped = control.replace(act, act.replace(", «lov/2025-05-27-18».p5]", "]"))
        ok, _, err = lean(dropped + claim, tmp)
        report("index-drop-para", not ok and "index_complete" in err, "an act's list leaves out § 6, which is then claimed missing", err)
        # without the rules layer too: its coverage of § 6 would also catch the drop
        ok, _, err = lean(re.sub(r"^#index_complete .*$", "", dropped.partition("namespace NoLaw.N.N0")[0], flags=re.M) + claim, tmp)
        report("index-drop-para-unchecked", ok, "the same without #index_complete and the rules builds: the index is what catches it", err)
        ok, _, err = lean(control.replace(act, act.replace("«lov/2025-05-27-18».p5]", "«lov/2025-05-27-18».p5, «lov/2025-05-27-18».p0]")), tmp)
        report("index-dup-para", not ok and "index_complete" in err, "an act's list holds § 1 twice", err)
        # the rules: the generator puts every rule on a node that exists, so these change the generated Lean
        head, _, rules = control.partition("namespace NoLaw.N.N0")
        for name, what, a, b in [
                ("rule-node-missing", "a rule's item names § 3 ledd 9, which does not exist",
                 r'(1988-05-06-22", some \d+, "§3"), "ledd-1", some (\d+)⟩', r'\1, "ledd-9", some \2⟩'),
                ("rule-item-dropped", "the item of § 3 ledd 2, a node in force, left out",
                 r'⟨⟨[^⟨⟩]*1988-05-06-22", some \d+, "§3", "ledd-2", some \d+⟩, \[[^\]]*\], (true|false)⟩, ', ""),
                ("rule-part-gap", "a part of § 3 starts at node 4, after the part before ends at 3",
                 r'\], 3, 6⟩', "], 4, 6⟩")]:
            mutant, k = re.subn(a, b, rules, count=1)
            ok, _, err = lean(head + "namespace NoLaw.N.N0" + mutant, tmp)
            report(name, k == 1 and not ok and "error" in err, what, err)
        # Plan K: the formal rules. The report states what Lean finds; a finding left out or added, a group split
        # or out of order, or a rule on a node that does not exist must fail
        D0 = load(HERE / "formal.jsonl")
        dcontrol = generate(S0, C0, R0, F0, tmp, formal=D0)
        ok, _, err = lean(dcontrol, tmp)
        report("d-control", ok, "the made-up formal rules generate a D layer that builds", err)
        dhead, _, drules = dcontrol.partition("namespace NoLaw.D.D0")
        for name, what, a, b in [
                ("d-hide-clash", "the report leaves out the clash between the lov and the forskrift made under it",
                 r"⟨\d+, \d+, \.clash, some \(true, \.superior\), true, false⟩, ", ""),
                ("d-wrong-winner", "the report says the forskrift wins that clash",
                 r"\.clash, some \(true, \.superior\), true, false⟩", ".clash, some (false, .superior), true, false⟩"),
                ("d-invent-clash", "the report claims a clash between the two age limits that never meet",
                 r"\] := by decide \+kernel", ", ⟨11, 12, .clash, none, false, false⟩] := by decide +kernel"),
                ("d-split-group", "a rule moved to another party's number, so its group mixes two parties",
                 r"(⟨\d+, ⟨[^⟨⟩]*⟩, \.must(?:Not)?, )(\d+)", lambda m: m.group(1) + str(int(m.group(2)) + 1)),
                ("d-order", "the groups' keys do not rise", r"\(\d+, \[", "(0, [")]:
            mutant, k = re.subn(a, b, drules, count=1 if name != "d-order" else 0)
            ok, _, err = lean(dhead + "namespace NoLaw.D.D0" + mutant, tmp)
            report(name, k >= 1 and not ok and "error" in err, what, err)
        d = copy.deepcopy(D0)
        d[0]["path"] = "ledd-9"
        ok, _, err = lean(generate(S0, C0, R0, F0, tmp, formal=d), tmp)
        report("d-node-missing", not ok and "error" in err, "a formal rule on § 3 ledd 9, which does not exist", err)
        cat = re.search(r"noncomputable def cat : List Act := \[«lov/2025-05-27-18»\.act\]", control).group(0)
        ok, _, err = lean(control.replace(cat, "noncomputable def cat : List Act := []"), tmp)
        report("index-drop-act", not ok and "index_complete" in err, "a bucket's catalogue leaves out its act", err)
        # the real build: a dangling `ok` reference generated in place fails `lake build`
        r = copy.deepcopy(R0)
        r[ref("ok")]["target"].update(para="§99")
        try:
            gen(dump(Path(tmp), {"s.jsonl": S0, "c.jsonl": C0, "r.jsonl": r, "f.jsonl": F0, "n.jsonl": N0}), ROOT)
            b = subprocess.run(["lake", "build"], cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT)
            out = b.stdout + b.stderr
            report("build-dangling", b.returncode != 0 and "Tactic `decide` proved that the proposition" in out,
                   "`lake build` with an `ok` reference to § 99 generated in place",
                   next((ln for ln in out.splitlines() if "error" in ln), ""))
        finally:
            gen(CANON, ROOT)
    print(f"{len(fails)} unexpected" + (": " + ", ".join(fails) if fails else ""))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
