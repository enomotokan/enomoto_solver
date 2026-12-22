"""組み合わせ c1 (def / all) を単独の記録 (rowkeep rkt・nodesep fn・treeinc gr, 種 1, 1T) と問題ごとに並べる。
比 = 腕の時間 / その記録の def の時間 (時間切れは tl で数える)。1 より小さいほど速い。"""
import json, glob, math, sys
from pathlib import Path
A = Path(__file__).resolve().parent.parent

def rd(fs):
    for f in fs:
        for l in open(f):
            l = l.strip()
            if l:
                yield json.loads(l)

def t(r, tl):
    res = r["result"]
    return res["time"] if res["status"] == "optimal" else float(tl)

def last(rows):  # 同じ鍵は最後の行
    d = {}
    for k, v in rows:
        d[k] = v
    return d

c1 = last(((r["problem"], r["tag"][3:]), r) for r in rd(sorted(glob.glob(str(A / "combo_20261222/res_c1*.jsonl")))) if r["seed"] == 1)
rk = last(((r["problem"], r["cfg"][:3]), r) for r in rd([A / "rowkeep_20261222/res_p58_Jhri.jsonl"]) if r["seed"] == 1 and r["cfg"] in ("def_t1", "rkt_t1"))
ns = last(((r["problem"], r["arm"]), r) for r in rd(glob.glob(str(A / "nodesep_20261222/res_p58prb*.jsonl"))) if r["seed"] == 1 and r["arm"] in ("def", "fn") and r.get("threads", 1) == 1)
tr = last(((r["problem"], r["tag"][4:]), r) for r in rd(glob.glob(str(A / "treeinc_20261222/res_p58gr_*.jsonl"))) if r["seed"] == 1 and r["tag"] in ("p58_def", "p58_gr"))

def ratio(d, p, a, b="def"):
    if (p, a) in d and (p, b) in d:
        ta, tb = t(d[p, a], d[p, a]["tl"]), t(d[p, b], d[p, b]["tl"])
        return max(ta, 0.05) / max(tb, 0.05)
    return None

probs = sorted({p for p, _ in c1}, key=lambda p: list(dict.fromkeys(p for p, _ in c1)).index(p))
f = lambda x: "-" if x is None else f"{x:.2f}"
print("| 問題 | def 秒 | all 秒 | all/def | rk | fn | gr | 単独の積 | 判定 |")
print("|---|---|---|---|---|---|---|---|---|")
lg = {"all": [], "prod": []}; ns_def = ns_all = 0
for p in probs:
    if (p, "def") not in c1 or (p, "all") not in c1:
        continue
    d, a = c1[p, "def"], c1[p, "all"]
    td, ta = t(d, d["tl"]), t(a, a["tl"])
    ns_def += d["result"]["status"] == "optimal"; ns_all += a["result"]["status"] == "optimal"
    rc = max(ta, .05) / max(td, .05)
    rs = [ratio(rk, p, "rkt"), ratio(ns, p, "fn"), ratio(tr, p, "gr")]
    pr = math.prod(x for x in rs if x is not None) if any(x is not None for x in rs) else None
    both_to = d["result"]["status"] != "optimal" and a["result"]["status"] != "optimal"
    if both_to:
        g = lambda r: f"{r['result'].get('objective')}/{r['result'].get('bound'):.6g}"
        j = f"両方時間切れ (目的値/下界 def {g(d)}, all {g(a)})"
    elif max(td, ta) < 2:
        j = "短い"
    elif pr is None:
        j = "単独なし"
    else:
        lr, lp = math.log(rc), math.log(pr)
        if abs(lr) < math.log(1.15) and abs(lp) < math.log(1.15):
            j = "ほぼ同じ"
        elif lr * lp > 0 and abs(lr) >= 0.5 * abs(lp):
            j = "足し合わさった" if abs(lr) >= abs(lp) * 0.8 else "同じ向き (弱まる)"
        elif lr * lp > 0:
            j = "同じ向き (弱まる)"
        else:
            j = "打ち消した/逆"
        lg["all"].append(lr); lg["prod"].append(lp)
    tf = lambda r, x: f"{x:.1f}" + ("" if r["result"]["status"] == "optimal" else "*")
    print(f"| {p} | {tf(d, td)} | {tf(a, ta)} | {rc:.2f} | {' | '.join(f(x) for x in rs)} | {f(pr)} | {j} |")
n = len(lg["all"])
if n:
    print(f"\n解けた数 def {ns_def} / all {ns_all}。2 秒以上で単独の記録がある {n} 問の幾何平均: all/def {math.exp(sum(lg['all'])/n):.3f}, 単独の積 {math.exp(sum(lg['prod'])/n):.3f}")
