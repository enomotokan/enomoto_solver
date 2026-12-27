"""MIP の組を並べる: python3 miptab.py <結果.jsonl>"""
import json, sys
for r in sorted(map(json.loads, open(sys.argv[1])), key=lambda r: (r["problem"], r["seed"], r["tag"] != "rdef", r["tag"])):
    x = r["result"]; f = lambda v: "-" if v is None else "%.7g" % v
    print("| " + " | ".join([r["problem"], str(r["seed"]), r["tag"], x["status"], "%.1f" % (x.get("time") or 0), "%.0f" % (r["work"] or 0), "%.1f" % (x.get("root_lp_time") or 0), f(x.get("root_lp_value")), f(x.get("bound")), f(x.get("objective")), str(x.get("nodes"))]) + " |")
