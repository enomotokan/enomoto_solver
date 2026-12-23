"""ob4 の集計: 共用の post を腕ごとに写して ana.py に渡す。python3 ana_ob4_FKBv.py res_ob4_FKBv.jsonl"""
import json, subprocess, sys, tempfile, os
rows = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as t:
    for r in rows:
        if r["tag"] == "ob4_post":
            for a in "phw": t.write(json.dumps(dict(r, tag=f"ob4{a}_post")) + "\n")
        else: t.write(json.dumps(r) + "\n")
subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ana.py"), t.name]); os.unlink(t.name)
