"""重みの形の集計: python3 sumw.py res_cmp_new.jsonl (問題ごとに def / p / nolp の終わりの値・下界・時間・試し、最後に良化・悪化・同じの数)"""
import json, re, sys
from collections import Counter, OrderedDict
from pathlib import Path
d = OrderedDict(); g = lambda x: "—" if x is None else f"{x:.7g}"; N = Counter()
for l in open(Path(__file__).parent / sys.argv[1]):
    r = json.loads(l); d.setdefault((r["problem"], r["seed"]), {})[r["arm"]] = r
for (p, s), v in d.items():
    b = v.get("def"); print(f"\n{p} (種 {s})")
    for a, r in v.items():
        bad = r["rc"] or r["status"] not in ("optimal", "time_limit", "infeasible") or max(r["viol"] or 0, r["intv"] or 0, r["dobj"] or 0) > 1e-6
        t = " ".join(f"[{'P' if q.startswith('PENTIER P:') else '根'} w {w[1]} {q.split('trials ')[1].split(';')[0]}]" for q in r["pen"] if (w := re.search(r"weight ([\d.]+)", q)))
        k = ""
        if b and a != "def":
            zb, z = b["objective"], r["objective"]
            sg = -1 if (b["bound"] or 0) > (zb if zb is not None else float("inf")) else 1
            if (r["status"], r["nodes"], z, r["bound"]) == (b["status"], b["nodes"], zb, b["bound"]): k = "同じ道"
            elif z == zb or (None not in (z, zb) and abs(z - zb) <= 1e-6 * max(1, abs(zb))): k = "同じ値" + (f" 時間比 {(r['time'] + 10) / (b['time'] + 10):.2f}" if "optimal" in (r["status"], b["status"]) else "")
            else: k = "良" if zb is None or (z is not None and sg * (z - zb) < 0) else "悪"
            N[a, k.split()[0]] += 1
        print(f"  {a:5s} {g(r['objective']):>12s} 下界 {g(r['bound']):>12s} ノード {r['nodes']} {r['status']} {r['time'] or 0:.1f} 秒 {k} {'要確認' if bad else ''} {t}")
print("\n", dict(N))
