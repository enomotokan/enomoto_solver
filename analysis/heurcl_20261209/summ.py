"""HEURCL の計測のまとめ: python summ.py res1t_*.jsonl → 標準出力 (表と合計)。
問題ごとに base と hc を並べる (状態・秒・目的値・最初の解の秒・primal integral)。primal integral は analysis/divebudget_20261127/pint.py と同じ
(γ(t) = |z(t) − z*| / max(|z(t)|, |z*|)、解のない間は 1、[0, TL] で積分して TL で割る。z* は scripts/miplib2017-v31.solu、履歴は ENOMOTO_MIP_TRACE_INC)。
HEURSTAT の行からヒューリスティクスごとの [呼んだ, 解を出した, 暫定解を更新した] を印ごとに足し、HEURCL の数え (hc) も足す。"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
R = Path(__file__).resolve().parents[2]
REF = {}
for l in open(R / "scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) >= 3 and t[0] in ("=opt=", "=best="):
        REF[t[1]] = float(t[2])


def pint(tr, ref, tl, obj):
    if ref is None:
        return None
    # 履歴は最小化形。最大化の問題は最後の目的値と符号を合わせる (rel240c の run.py と同じ)
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    g = lambda z: 0.0 if abs(z - ref) <= 1e-9 * max(1.0, abs(ref)) else (1.0 if z * ref < 0 else abs(z - ref) / max(abs(z), abs(ref)))
    area, tp, gam = 0.0, 0.0, 1.0
    for t, z in tr:
        t = min(t, tl)
        area += gam * (t - tp)
        tp, gam = t, g(z)
    area += gam * (tl - tp)
    return area / tl


import os
TAGS = tuple(os.environ.get("TAGS", "base hc").split())
rows = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        rows[(r["problem"], r["threads"], r["seed"], r["tag"])] = r
heur = {t: defaultdict(lambda: [0, 0, 0]) for t in TAGS}
hc = {t: [0] * 16 for t in TAGS}
probs = sorted({(p, th, s) for p, th, s, _ in rows})
print(f"{'問題':28s} {'th':>2s} {'種':>2s} | {'base 状態':>10s} {'秒':>6s} {'最初':>6s} {'pint':>6s} | {'hc 状態':>10s} {'秒':>6s} {'最初':>6s} {'pint':>6s} | 目的値 base / hc")
agg = {t: [] for t in TAGS}
for p, th, s in probs:
    line = f"{p:28s} {th:2d} {s:2d} |"
    objs = []
    for t in TAGS:
        r = rows.get((p, th, s, t))
        if r is None:
            line += f" {'-':>10s} {'':>6s} {'':>6s} {'':>6s} |"
            objs.append(None)
            continue
        res = r["result"]
        tl = r["tl"]
        st = res.get("status")
        sec = res.get("time") or tl
        fs = res.get("first_solution_time")
        pi = pint(res.get("trace") or [], REF.get(p), tl, res.get("objective"))
        agg[t].append((p, th, s, st, sec, fs, pi))
        line += f" {str(st):>10s} {sec:6.1f} {fs if fs is None else round(fs, 1)!s:>6s} {'-' if pi is None else f'{pi:.3f}':>6s} |"
        objs.append(res.get("objective"))
        for k in r.get("keep", []):
            if k.startswith("HEURSTAT: "):
                d = json.loads(k[len("HEURSTAT: "):])
                for name, v in d["heur"].items():
                    for i in range(3):
                        heur[t][name][i] += v[i]
                for i, v in enumerate(d["hc"]):
                    hc[t][i] += v
    print(line + f" {objs[0]} / {objs[1]}")
print()
common = [(a, b) for a in agg[TAGS[0]] for b in agg[TAGS[1]] if a[:3] == b[:3]]
def sgm(xs, sh=1.0):
    return math.exp(sum(math.log(x + sh) for x in xs) / len(xs)) - sh if xs else float("nan")
for t, i in ((TAGS[0], 0), (TAGS[1], 1)):
    xs = [c[i] for c in common]
    solved = sum(1 for x in xs if x[3] == "optimal")
    pis = [x[6] for x in xs if x[6] is not None]
    fss = [x[5] for x in xs if x[5] is not None]
    print(f"{t}: 組 {len(xs)} 解けた {solved} 秒 SGM(1) {sgm([x[4] for x in xs]):.2f} 最初の解あり {len(fss)} 最初の解の秒 SGM(1) {sgm(fss):.2f} "
          f"pint 平均 {sum(pis) / max(1, len(pis)):.4f} (問題 {len(pis)})")
# 両方に最初の解がある組での最初の解の秒の比と、pint の差の内訳
both = [(a, b) for a, b in common if a[5] is not None and b[5] is not None]
print(f"最初の解の秒 (両方ある {len(both)} 組) SGM(1) base {sgm([a[5] for a, _ in both]):.2f} / hc {sgm([b[5] for _, b in both]):.2f}")
dp = [(b[6] - a[6], a[0]) for a, b in common if a[6] is not None and b[6] is not None]
print("pint の差 (hc − base) が大きい組:", [(p, round(d, 3)) for d, p in sorted(dp) if abs(d) >= 0.005])
print()
print("ヒューリスティクスごと [呼んだ, 解を出した, 暫定解を更新した] (base / hc)")
for name in sorted(set(heur[TAGS[0]]) | set(heur[TAGS[1]])):
    print(f"  {name:28s} {heur[TAGS[0]][name]} / {heur[TAGS[1]][name]}")
print("HEURCL の数え (hc): 選び直し, 選んだ本数の和, 伝播, 矛盾 (LP の前に引き返し), 締めた境界, 捨てたサブ MIP, 行で渡した節, 行を渡したサブ MIP, 矛盾 d, r, n")
print("  ", hc[TAGS[1]])
