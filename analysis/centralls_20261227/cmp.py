"""既定と札を同じ (問題, 種) で並べる表: python3 cmp.py res.jsonl。末尾に合計 (時間切れは制限時間で数える、時間はずらし 1 秒の幾何平均)"""
import json, math, sys
from collections import defaultdict
D = defaultdict(dict)
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); D[r["problem"], r["seed"], r["tl"]]["def" if r["tag"].startswith("def") else "new"] = r
g = lambda x, n=7: "-" if x is None else f"{x:.{n}g}"
lr = []; c = defaultdict(int); bad = []
for (p, s, tl), v in sorted(D.items()):
    if len(v) < 2: continue
    a, b = v["def"]["result"], v["new"]["result"]
    T = [min(q.get("time") or tl, tl) if q["status"] in ("optimal", "infeasible") else tl for q in (a, b)]
    lr.append(math.log((T[1] + 1) / (T[0] + 1)))
    oa, ob = a.get("objective"), b.get("objective")
    sa, sb = (q["status"] in ("optimal", "infeasible") for q in (a, b))
    c["解けた 既定"] += sa; c["解けた 札"] += sb
    c["解あり 既定"] += oa is not None; c["解あり 札"] += ob is not None
    k = "=" if oa == ob or (oa is not None and ob is not None and abs(oa - ob) <= 1e-6 * max(1, abs(oa))) else "解↑" if oa is None else "解↓" if ob is None else ("小" if ob < oa else "大")
    c["最後の値 " + k] += 1
    if sa and sb and k != "=": bad.append(p)
    print(f"{p:24} s{s} {a['status'][:6]:6} {b['status'][:6]:6} t {T[0]:6.1f} {T[1]:6.1f} n {a.get('nodes')!s:>6} {b.get('nodes')!s:>6} obj {g(oa,8):>10} {g(ob,8):>10} {k:3} bd {g(a.get('bound')):>9} {g(b.get('bound')):>9} "
          f"1st {g(a.get('first_solution_time'),4):>6} {g(b.get('first_solution_time'),4):>6} {a.get('warn') or ''}{b.get('warn') or ''}")
print(dict(c)); print(f"時間の比 (札/既定) {math.exp(sum(lr)/len(lr)):.4f}  n={len(lr)}  両方解けて値が違う: {bad}")
