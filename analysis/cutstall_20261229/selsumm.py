"""4 節の表: python3 selsumm.py [res_sel.jsonl] → 問題ごとの秒の比と、試しの時点の印 6 つで選んだときの見積もり。
秒の比は (秒+10) の比。印は、ループの始めから k 巡たった所の (下界の伸び, 手間, 分数の列の数)。同点なら既定を採る。"""
import json, math, sys
from collections import defaultdict
R = {}
for r in map(json.loads, open(sys.argv[1] if len(sys.argv) > 1 else "res_sel.jsonl")): R[r["p"], r["arm"], r["seed"]] = r
P = sorted({p for p, a, s in R}); S = sorted({s for p, a, s in R if all((q, b, s) in R for q in P for b in ("D", "Sr"))})
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")  # noqa: E731
q = lambda p, s: (R[p, "Sr", s]["time"] + 10) / (R[p, "D", s]["time"] + 10)  # noqa: E731
def at(r, k):
    L = r["loops"][0]["rounds"] if r["loops"] else []
    if not L: return None
    i = min(k, len(L) - 1); x = L[i]; nf = L[i - 1][6] if i and len(L[i - 1]) > 6 else None
    return x[1] - L[0][1], (x[2] - L[0][2]) / 1e9, nf
def pick(p, s, k, sig):
    d, z = at(R[p, "D", s], k), at(R[p, "Sr", s], k)
    if d is None or z is None: return False
    tol = 1e-6 * max(1.0, abs(R[p, "D", s]["loops"][0]["rounds"][0][1]))
    if sig == "伸び": return z[0] > d[0] + tol
    if sig == "伸び÷手間": return max(z[0], 0) / max(z[1], 1e-9) > max(d[0], tol) / max(d[1], 1e-9)
    return z[2] is not None and d[2] is not None and z[2] < d[2]
print(f"種 {S}\n\n| 問題 | 既定の秒 | 足切りなしの秒 | 比 | 6 巡の伸び 既定 → なし | 6 巡で道筋が同じ |\n|---|---|---|---|---|---|")
rat = {}
for p in P:
    rat[p] = gm([q(p, s) for s in S]); t = lambda a: "・".join(("" if R[p, a, s]["status"] != "time_limit" else ">") + f"{R[p, a, s]['time']:.1f}" for s in S)  # noqa: E731
    g = [(at(R[p, "D", s], 6), at(R[p, "Sr", s], 6)) for s in S]
    print(f"| {p} | {t('D')} | {t('Sr')} | {rat[p]:.2f} | " + "・".join(f"{a[0]:.6g} → {b[0]:.6g}" if a and b else "—" for a, b in g) + f" | {sum(bool(a and b and abs(a[0] - b[0]) < 1e-6 * max(1, abs(a[0])) and a[2] == b[2]) for a, b in g)}/{len(S)} |")
print(f"\nいつも足切りなし: 比 {gm([q(p, s) for p in P for s in S]):.3f}  種ごと", [round(gm([q(p, s) for p in P]), 3) for s in S])
print("いつも速い側 (後知恵の上限):", round(gm([min(1, q(p, s)) for p in P for s in S]), 3), " 問題ごとの平均で速い側:", round(gm([min(1, rat[p]) for p in P]), 3))
W = [p for p in ("neos-911970", "neos-1456979", "neos-3627168-kasai") if rat[p] <= 0.8]; print("取るべき得 (比 0.80 以下):", W)
print("\n| 印 | 比 | 足切りなしを選んだ問題 (種の数) | 線 1: 得の問題で 2 種以上 | 線 1: 10teams | 1.25 倍を越える問題 | 線 |\n|---|---|---|---|---|---|---|")
for k in (1, 6):
    for sig in ("伸び", "伸び÷手間", "分数の列"):
        c = {p: [pick(p, s, k, sig) for s in S] for p in P}; v = {p: gm([q(p, s) if c[p][i] else 1.0 for i, s in enumerate(S)]) for p in P}; tot = gm(list(v.values()))
        ok1 = bool(W) and all(sum(c[p]) >= 2 for p in W); ten = not any(c["10teams"]) if "10teams" in c else None; bad = {p: round(x, 2) for p, x in v.items() if x > 1.25}
        print(f"| {k} 巡・{sig} | {tot:.3f} | {'、'.join(f'{p} {sum(c[p])}' for p in P if any(c[p]))} | {'・'.join(f'{p} {sum(c[p])}' for p in W)} | {'選ばず' if ten else '選んだ'} | {bad or 'なし'} | {'満たす' if ok1 and ten and tot < 1 and not bad else '×'} |")
