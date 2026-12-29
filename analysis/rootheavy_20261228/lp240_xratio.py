"""内点法 + クロスオーバーの手間の「実際 ÷ 見込み」の散りと、その分位から見込みの倍率を決めたときの交互の机上の秒: python3 lp240_xratio.py <二段解法 (.def) の置き場> <内点法 (.xo) の置き場> (lptick.py の出力)
見込み = 33 回 × 反復 1 回の手間 (用意は別に数える)。実際 = 反復の手間 + 押し出しの手間。机上の交互は手間で番を決め、秒は各側の実測の秒/手間で直す。前処理は両側に共通の 1 回"""
import glob, json, math, random, re, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
IC = np.array([34.1, 313, 440, 0.0203, 0.866, 1.38, 1.79, 0.155, 1.01, 1.63, 0, 208]) * 1e-9
W = np.array([3.48, 0, 0, 0, 0, 0, 9063.0, 2.11, 2.11]) * 1e-9  # LP・LPIT・LU・LUM
SET = [0, 1, 2]  # 用意: 組・並べ替え
def rd(f):
    o = open(f, errors="replace").read(); L = []
    for m in re.finditer(r"LPTK (\w+) (\S+) raw (\[.*?\]) lt (\[.*?\]) ipmc (\[.*?\])", o): L.append((m[1], float(m[2]), np.array(json.loads(m[3]), float) @ W, np.resize(np.array(json.loads(m[5]) + [0, 0], float), 12) * IC))
    r = re.search(r"RES (\S+)(?: (\S+))?", o); it = [int(x) for x in re.findall(r"IPM end status=\w+ iters=(\d+)", o)]
    return L, (r[1] if r else "?"), float(r[2]) if r and r[2] else None, it
X = {}
for f in glob.glob(sys.argv[2] + "/*.xo"):
    p = Path(f).stem; L, st, t, it = rd(f); e = [x for x in L if x[0] == "ipm_end"]
    if not e or not it or st != "optimal": continue
    z = L[-1]; setup = sum(e[0][3][k] for k in SET); loop = e[0][3].sum() - setup; one = loop / (it[0] + 1)
    X[p] = dict(setup=setup, one=one, it=it[0], loop=loop, rest=z[2] + z[3].sum() - e[0][3].sum(), sec=z[1] - L[0][1], full=t, r=(loop + z[2] + z[3].sum() - e[0][3].sum()) / (33 * one), r0=loop / (33 * one))
def q(v, *k): v = sorted(v); return [round(float(np.quantile(v, x)), 2) for x in k]
big = [x for x in X.values() if x["sec"] >= 0.5]
K = (0.1, 0.25, 0.5, 0.75, 0.9)
print("解けた xo", len(X), "0.5 秒以上", len(big)); print("実際 ÷ 見込み (全体) 10・25・50・75・90%:", q([x["r"] for x in X.values()], *K), " 0.5 秒以上:", q([x["r"] for x in big], *K)); print("反復だけ:", q([x["r0"] for x in big], *K), " 1 を越える割合", round(sum(x["r"] > 1 for x in big) / len(big), 2), " 2 を越える割合", round(sum(x["r"] > 2 for x in big) / len(big), 2))
D = {r["p"]: r for r in map(json.loads, open(Path(__file__).with_name("lp240_alt3.jsonl"))) if r["arm"] == "def"}
D0 = {r["p"]: r for r in map(json.loads, open(Path(__file__).with_name("lp240_alt2.jsonl"))) if r["arm"] == "def"}
xo = {r["p"]: r for r in map(json.loads, open(Path(__file__).with_name("lp240.jsonl"))) if r["arm"] == "xo"}
A = {}
for f in glob.glob(sys.argv[1] + "/*.def"):
    p = Path(f).stem; L, st, t, _ = rd(f)
    if len(L) < 2: continue
    A[p] = dict(w=L[-1][2] - L[0][2], sec=L[-1][1] - L[0][1], st=st, pre=L[0][1])
TL = 300
P = [p for p in A if p in X and (p in D or p in D0)]
def sim(p, k, ratio=2.0):
    a, x = A[p], X[p]; full = min((D.get(p) or D0[p])["t"] or TL, TL)
    sa = a["sec"] / max(a["w"], 1e-9); wa = max(a["w"], 1e-9) * (max(full, a["sec"]) / max(a["sec"], 1e-9)) if a["st"] != "optimal" else a["w"]
    if a["st"] != "optimal" and full >= TL: wa = math.inf
    wx = x["setup"] + x["loop"] + x["rest"]; sx = x["sec"] / max(wx, 1e-9); scale = full / a["sec"] if a["st"] == "optimal" and a["sec"] > 0.05 else 1
    # 番: 二段解法が用意 + k×33×反復まで進む。その後 2 倍ずつ
    ua, ux = x["setup"] + k * 33 * x["one"], 0.0
    if wa <= ua: return full
    pay = lambda u, v: min(TL, u * sa * scale + v * sx)
    while True:
        ux = max(ux, ratio * ua)
        if wx <= ux: return pay(ua, wx)
        ua = ratio * ux
        if wa <= ua: return min(TL, full + ux * sx)
g = lambda f, Q, s: math.exp(sum(math.log((f(p) + s) / (min((D.get(p) or D0[p])["t"] or TL, TL) + s)) for p in Q) / len(Q))
print("机上に使えた問題", len(P)); Q1 = [p for p in P if ((D.get(p) or D0[p])["t"] or TL) >= 1 or X[p]["sec"] >= 1]
for k in (0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 16): print("倍率", k, "全部 %.3f/%.3f" % tuple(g(lambda p: sim(p, k), P, s) for s in (1, 10)), "1 秒以上 (%d) %.3f/%.3f" % (len(Q1), *(g(lambda p: sim(p, k), Q1, s) for s in (1, 10))), "和 %.0f" % sum(sim(p, k) for p in Q1))
print("既定の和 %.0f 理想 %.3f" % (sum(min((D.get(p) or D0[p])["t"] or TL, TL) for p in Q1), g(lambda p: min(min((D.get(p) or D0[p])["t"] or TL, TL), X[p]["sec"]), Q1, 1)))
print("分位を半分の問題で決めて残り半分で見る (200 回の平均, 秒+1):")
for u in (0.5, 0.6, 0.7, 0.75, 0.8, 0.9, 0.95):
    R = []; ks = []
    for s in range(200):
        random.seed(s); z = P[:]; random.shuffle(z); h = set(z[: len(z) // 2]); k = float(np.quantile([X[p]["r"] for p in h if X[p]["sec"] >= 0.5], u)); T = [p for p in Q1 if p not in h]; R.append(g(lambda p: sim(p, k), T, 1)); ks.append(k)
    print(f"  {u:.0%} 点: 倍率 {np.mean(ks):.2f} (幅 {min(ks):.2f}〜{max(ks):.2f}) → {np.mean(R):.3f}")
# 時間内に終わらなかった問題は、そこまでの「手間 ÷ 見込み」を下限として入れる (Kaplan-Meier)
C = []; no = []
for f in glob.glob(sys.argv[2] + "/*.xo"):
    p = Path(f).stem
    if p in X: continue
    L, st, t, it = rd(f); e = [x for x in L if x[0] == "ipm_end"]
    if not e or not it or it[0] < 1: no.append(p); continue
    setup = sum(e[0][3][k] for k in SET); loop = e[0][3].sum() - setup; one = loop / (it[0] + 1); z = L[-1]
    if one > 0: C.append((max((loop + z[2] + z[3].sum() - e[0][3].sum()) / (33 * one), it[0] / 33), 0, p))
def km(E, C, us=(0.25, 0.5, 0.6, 0.7, 0.75)):
    Z = sorted([(x, 1) for x in E] + [(c[0], 0) for c in C]); n = len(Z); S = 1.0; o = {}
    for i, (x, d) in enumerate(Z):
        if d: S *= 1 - 1 / (n - i)
        for u in us:
            if u not in o and 1 - S >= u: o[u] = round(x, 2)
    return o
print("終わらなかった", len(C), "手がかりなし", len(no), no); print("打ち切りを入れた分位 (0.5 秒以上):", km([x["r"] for x in big], C))
