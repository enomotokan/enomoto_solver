#!/usr/bin/env python3
"""STRONGLP1 本計測の集計 (cpsatab 11 問・P58・強い LP の木の働き)。primalset 56 問は ../primalset_20261211/summ.py で出す。

使い方: python analysis/stronglp1_20261211/analyze.py   (res_s*.jsonl をまとめて読む)
  - 同じ (問題, 腕, 種, 上限) の行が重なるとき (savsched1 の OOM の回し直し) は最初の行を使う。
  - 主ギャップ・primal integral は primalset の summ.py と同じ定義 (既知の値は rel240c の solu.json)。
  - P58 の時間の比: 両腕とも解けた組で、ずらし 1 秒の幾何平均の比 (slp / def)。時間切れは上限の秒で入れた比も出す。
"""
import importlib.util
import json
import math
from collections import defaultdict, Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("summ", HERE.parent / "primalset_20261211" / "summ.py")
summ = importlib.util.module_from_spec(spec); spec.loader.exec_module(summ)

R = {}
dup = 0
for f in sorted(HERE.glob("res_s*.jsonl")):
    for l in open(f):
        d = json.loads(l)
        k = (d["problem"], d["arm"], d["seed"], d["tl"])
        if k in R:
            dup += 1; continue
        d["_f"] = f.name
        R[k] = d
print(f"行 {len(R)} (重なりを落とした行 {dup})")
st = Counter((d["arm"], d["tl"], d["result"]["status"]) for d in R.values())
print("状態:", dict(sorted(st.items())))


def sgm(xs, s=1.0):
    return math.exp(sum(math.log(x + s) for x in xs) / len(xs)) - s


def ok(d):
    return d["result"]["status"] == "optimal"


# 食い違い: optimal の目的値が腕・種の間で違う問題
obj = defaultdict(set)
for (p, a, s, tl), d in R.items():
    if ok(d):
        obj[p].add(round(d["result"]["objective"], 6))
print("optimal の目的値の食い違い:", {p: v for p, v in obj.items() if len(v) > 1} or "なし")

# ---- 600 秒の組 (cpsat と both) ----
print("\n== cpsatab 11 問 (600 秒、set が cpsat か both) ==")
cp = sorted({p for (p, a, s, tl), d in R.items() if tl == 600 and d["set"] in ("cpsat", "both")})
rows = []
for p in cp:
    for s in (1, 2, 3):
        a, b = R.get((p, "def", s, 600)), R.get((p, "slp", s, 600))
        if a and b:
            rows.append((p, s, a, b))
for name, f in (("最初の解 SGM (秒)", lambda d: d["result"].get("first_solution_time") or 600.0),):
    print(f"  {name}: def {sgm([f(a) for _,_,a,_ in rows]):.1f} / slp {sgm([f(b) for _,_,_,b in rows]):.1f}")
pis = [(summ.pi(a["result"].get("trace"), p, 600), summ.pi(b["result"].get("trace"), p, 600)) for p, s, a, b in rows]
pis = [x for x in pis if x[0] is not None]
w = sum(1 for x, y in pis if y < x - 1e-9); l = sum(1 for x, y in pis if y > x + 1e-9)
print(f"  PI 平均: def {sum(x for x,_ in pis)/len(pis):.4f} / slp {sum(y for _,y in pis)/len(pis):.4f} (組 {len(pis)}、slp 勝ち/負け {w}/{l})")
gs = [(summ.gap(a["result"].get("objective"), p), summ.gap(b["result"].get("objective"), p)) for p, s, a, b in rows]
gs = [x for x in gs if x[0] is not None]
print(f"  最終の主ギャップ平均: def {sum(x for x,_ in gs)/len(gs):.4f} / slp {sum(y for _,y in gs)/len(gs):.4f}")
sol = [(ok(a), ok(b)) for _, _, a, b in rows]
print(f"  解けた回: def {sum(x for x,_ in sol)} / slp {sum(y for _,y in sol)} (組 {len(rows)})")
print("  問題ごと (種 1〜3 の PI 平均 def→slp、最終の目的値 def | slp):")
for p in cp:
    rr = [(a, b) for q, s, a, b in rows if q == p]
    pa = [summ.pi(a["result"].get("trace"), p, 600) for a, _ in rr]; pb = [summ.pi(b["result"].get("trace"), p, 600) for _, b in rr]
    pis_s = f"{sum(pa)/len(pa):.3f}→{sum(pb)/len(pb):.3f}" if None not in pa + pb else "-"
    za = [a["result"].get("objective") for a, _ in rr]; zb = [b["result"].get("objective") for _, b in rr]
    f = lambda zs: ",".join("-" if z is None else f"{z:.6g}" for z in zs)
    print(f"    {p:28s} PI {pis_s:13s} z {f(za)} | {f(zb)}")

# ---- P58 (60 秒) ----
print("\n== P58 4T 60 秒 ==")
pp = sorted({p for (p, a, s, tl) in R if tl == 60})
both, td, ts, sd, ss = [], [], [], 0, 0
per = []
for p in pp:
    for s in (1, 2, 3):
        a, b = R.get((p, "def", s, 60)), R.get((p, "slp", s, 60))
        if not (a and b):
            continue
        sd += ok(a); ss += ok(b)
        ta = a["result"]["time"] if ok(a) else 60.0; tb = b["result"]["time"] if ok(b) else 60.0
        td.append(ta); ts.append(tb)
        if ok(a) and ok(b):
            both.append((ta, tb))
        per.append((p, s, ta, tb, ok(a), ok(b)))
print(f"  組 {len(td)}、解けた回 def {sd} / slp {ss}")
print(f"  両方解けた {len(both)} 組: SGM def {sgm([x for x,_ in both]):.2f}s / slp {sgm([y for _,y in both]):.2f}s、比 {sgm([y for _,y in both])/sgm([x for x,_ in both]):.3f}")
print(f"  全組 (時間切れは 60 秒): SGM def {sgm(td):.2f}s / slp {sgm(ts):.2f}s、比 {sgm(ts)/sgm(td):.3f}")
pr = defaultdict(list)
for p, s, ta, tb, oa, ob in per:
    pr[p].append((ta, tb, oa, ob))
big = sorted(((sgm([y for _, y, _, _ in v]) + 1) / (sgm([x for x, _, _, _ in v]) + 1), p, v) for p, v in pr.items())
print("  問題ごとの比 (ずらし 1 秒の SGM、slp/def) の小さい順 5・大きい順 5:")
for r, p, v in big[:5] + big[-5:]:
    print(f"    {p:24s} {r:.2f}  def {[round(x,1) for x,_,_,_ in v]} slp {[round(y,1) for _,y,_,_ in v]}")
only = [(p, s, oa, ob) for p, s, ta, tb, oa, ob in per if oa != ob]
print("  片方だけ解けた組:", only or "なし")

# ---- 強い LP の木の働き (slp 腕の STRONGLP1 行) ----
print("\n== 強い LP の木 (slp 腕、STRONGLP1 の行) ==")
import re
agg = defaultdict(lambda: Counter())
inc_runs = []
roles = Counter()
for (p, a, s, tl), d in R.items():
    if a != "slp":
        continue
    lines = d["result"].get("slp_lines") or []
    g = "600" if tl == 600 else "p58"
    agg[g]["runs"] += 1
    if not lines:
        agg[g]["no_line"] += 1
    for ln in lines:
        m = re.search(r"nodes (\d+) sep rounds (\d+) \(in plunges (\d+)\) cuts added (\d+) sep secs ([\d.]+) pool rounds (\d+) pool cuts (\d+) incumbents (\d+) gain sum ([-\d.e+]+)", ln)
        if m:
            n, sr, sp, ca, ss_, pr_, pc, inc, gain = m.groups()
            for k, v in (("nodes", n), ("sep_rounds", sr), ("cuts", ca), ("pool_cuts", pc), ("inc", inc)):
                agg[g][k] += int(v)
            agg[g]["sep_secs"] += float(ss_)
            if int(inc) > 0:
                inc_runs.append((p, s, tl, int(inc)))
        m = re.search(r"default (\d+)/(\d+) ([\d.]+)s strong (\d+)/(\d+) ([\d.]+)s", ln)
        if m:
            hd, nd, sd_, hs, ns, ss2 = m.groups()
            roles["def_hits"] += int(hd); roles["def_n"] += int(nd); roles["def_secs"] += float(sd_)
            roles["str_hits"] += int(hs); roles["str_n"] += int(ns); roles["str_secs"] += float(ss2)
        if "incumbent" in ln and "roles" not in ln and "nodes" not in ln:
            agg[g]["inc_lines"] += 1
for g, c in agg.items():
    print(f"  {g}: " + ", ".join(f"{k} {round(v,1) if isinstance(v,float) else v}" for k, v in c.items()))
print("  強い木が暫定解を出した回:", len(inc_runs), sorted(inc_runs)[:30])
print("  役の選び (a の Thompson、全 slp 回の和):", dict(roles))
