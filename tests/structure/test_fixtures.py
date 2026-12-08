"""Lane A's done check on the fixtures, plus the fields check_fixtures.py does not compare.

  python3 tests/structure/test_fixtures.py     (or pytest)
"""
import json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_fixtures():
    out = tempfile.mkdtemp()
    run = lambda *a: subprocess.run([sys.executable, *a], cwd=ROOT, capture_output=True, text=True)
    p = run("tools/parse_lovdata.py", "fixtures/xml", "--out", out)
    assert p.returncode == 0, p.stderr
    p = run("tools/check_fixtures.py", "--against", f"{out}/structure.jsonl")
    assert p.returncode == 0 and "against: 0 missing, 0 extra" in p.stdout, p.stdout

    cat = {r["id"]: r for r in map(json.loads, open(f"{out}/catalogue.jsonl", encoding="utf-8"))}
    rows = list(map(json.loads, open(f"{out}/structure.jsonl", encoding="utf-8")))
    at = lambda act, para, path: next(r for r in rows if (r["act"], r["para"], r["path"]) == (act, para, path))
    assert cat["lov/1950-07-14-10"]["date_in_force"] is None and cat["lov/1950-07-14-10"]["lang"] == "nn"
    assert cat["lov/1950-07-14-10"]["drops_repealed"] and not cat["lov/1988-05-06-22"]["drops_repealed"]
    assert cat["lov/2010-12-17-84"]["amending"] and not cat["lov/2025-05-27-18"]["amending"]
    assert cat["forskrift/2014-07-01-1019"]["hjemmel"][:2] == ["lov/2007-02-16-9/§6", "lov/2007-02-16-9/§9"]
    assert at("lov/2010-12-17-84", "§12-17", "")["amends"] == "lov/2005-06-10-44"
    assert at("lov/1988-05-06-22", "§5", "ledd-1")["text"] == "Loven trer i kraft fra den tid Kongen bestemmer."  # no footnote
    assert at("lov/2025-05-27-18", "§4", "ledd-1")["tail"].endswith("artikkel 16 nr. 3.")
    assert at("forskrift/2014-07-01-1019", "§16", "ledd-3")["xml_id"] == "paragraf-19-ledd-3"
    assert at("forskrift/2014-07-01-1019", "§16", "ledd-3/punkt-3")["label"] == "3"  # <ul>: by position (SCHEMA 2)
    assert all(r["xml_id"] for r in rows)

    sys.path.insert(0, f"{ROOT}/tools")
    from parse_lovdata import REPEALED  # SCHEMA 3's examples
    assert all(REPEALED.search(t) for t in ["(Opphevet)", "(Oppheva)", "(Opphevet ved lov 20. juni 2003 nr. 45).",
                                            "Kapittel 7. (Opphevet)"])
    assert not any(REPEALED.search(t) for t in ["Opphevet", "(Opphevelse av vedtak)", "(Opphevet) Foreldelse"])


if __name__ == "__main__":
    test_fixtures()
    print("ok")
