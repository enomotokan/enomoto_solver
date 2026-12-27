"""1 節: rel240f の def_t1 と def_t4 (種 1) の突き合わせ: python3 pair.py。計測はしない。
時間切れ・解けない回は 600 秒で数える。1T の時間が 10 秒以上で、少なくとも片方で解けた問題だけ。読む行の規則は rel240f の summ_cmp.py と同じ。"""
import glob, json, math, os, statistics as st
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); D = R0 + "/rel240f_20261223"; R = {}
for f in sorted(glob.glob(D + "/res_s*.jsonl")):
    for l in open(f):
        r = json.loads(l); k = (r["problem"], r["cfg"])
        if r["seed"] == 1 and (k not in R or r["result"].get("status") != "crash"): R[k] = r
ok = lambda r: r["result"].get("status") in ("optimal", "infeasible")
T = lambda r: min(r["result"].get("time") or 600, 600) if ok(r) else 600.0
cpu = lambda r: r["cpu"].split("@ ")[1][:4]
P = sorted({p for p, c in R}); rows = []; both = lost = short = 0
for p in P:
    a, b = R.get((p, "def_t1")), R.get((p, "def_t4"))
    if not a or not b: lost += 1; continue
    if not ok(a) and not ok(b): both += 1; continue
    if T(a) < 10: short += 1; continue
    rows.append((T(b) / T(a), p, T(a), T(b), ok(a), ok(b), a, b))
rows.sort(reverse=True)
print(f"問題 {len(P)}、片方の回がない {lost}、両方とも解けない {both}、1T が 10 秒未満 {short}、残り {len(rows)}")
print(f"両方解けた {sum(r[4] and r[5] for r in rows)}、1T だけ {sum(r[4] and not r[5] for r in rows)}、4T だけ {sum(r[5] and not r[4] for r in rows)}、1T と 4T の台の型が違う {sum(cpu(r[6]) != cpu(r[7]) for r in rows)}")
q = [r[0] for r in rows if r[4] and r[5]]; d = st.quantiles(q, n=20)
print(f"4T/1T の比 (両方解けた): 幾何平均 {math.exp(st.mean(map(math.log, q))):.3f}、最小 {min(q):.2f}、10% {d[1]:.2f}、25% {d[4]:.2f}、中央 {st.median(q):.2f}、75% {d[14]:.2f}、90% {d[17]:.2f}、最大 {max(q):.2f}")
for lo, hi in ((0, .25), (.25, .4), (.4, .6), (.6, .8), (.8, 1), (1, 1.25), (1.25, 99)): print(f"  [{lo}, {hi}) {sum(lo <= x < hi for x in q)}")
for lo, hi in ((10, 60), (60, 200), (200, 601)):
    x = [r[0] for r in rows if r[4] and r[5] and lo <= r[2] < hi]
    print(f"  1T {lo}〜{hi} 秒: {len(x)} 問、幾何平均 {math.exp(st.mean(map(math.log, x))):.3f}、0.8 以上 {sum(v >= .8 for v in x)}")
print("\n| 問題 | 1T 秒 | 4T 秒 | 4T/1T | 1T ノード | 4T ノード | 根の LP 秒 1T | 4T | 型 |\n|---|---|---|---|---|---|---|---|---|")
for q, p, a, b, oa, ob, ra, rb in rows:
    if q < .8 or not oa: continue
    x, y = ra["result"], rb["result"]
    print(f"| {p} | {a:.1f} | {b:.1f}{'' if ob else ' (' + str(y.get('status')) + ')'} | {q:.2f} | {x.get('nodes')} | {y.get('nodes')} | {(x.get('root_lp_time') or 0):.1f} | {(y.get('root_lp_time') or 0):.1f} | {'a' if not ob else 'b'} |")
