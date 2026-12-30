"""収束の途中で内点法の手間の見込みを引き直すときの机上の秒: python3 reest_sim.py <.def の置き場> <.xo の置き場> <reest_trace.py の出力> <問題の一覧>
内点法が時間内に終わらなかった問題も入れる (手間は、途中までの反復 1 回の手間 × 道筋。終わりは無限大)。番の規則は本体と同じ (見込みに着くまで二段解法、その後 2 倍ずつ)。
引き直し: 反復 k で見込みの合計 T が出たら、二段解法が T に着くまで内点法を待たせる (alt_reserve)。延ばし: T で終わる見込みなら、内点法の番を T まで延ばす"""
import contextlib, io, json, math, random, sys
from pathlib import Path
H = Path(__file__).resolve().parent; av = sys.argv[:]; sys.argv = ["x", av[1], av[2]]
import re, glob
src = (H / "lp240_xratio.py").read_text()
with contextlib.redirect_stdout(io.StringIO()): exec(compile(src, str(H / "lp240_xratio.py"), "exec"))
fs = (H / "reest_fit.py").read_text(); fs = fs[fs.index("def pred2"):fs.index("if R:")]; exec(fs)
TR_ = {r["p"]: r for r in map(json.loads, open(av[3]))}; PL = open(av[4]).read().split(); Q = {}
def fin(p): return min((D.get(p) or D0[p])["t"] or TL, TL)
for p in PL:
    if p not in A or p not in TR_ or not TR_[p]["raw"] or not (p in D or p in D0): continue
    L, st, t, it = rd(sys.argv[2] + f"/{p}.xo"); e = [x for x in L if x[0] == "ipm_end"]; z = L[-1] if L else None
    tr = TR_[p]; s = max([0] + [i for i in range(1, len(tr["rel"])) if tr["rel"][i][0] <= tr["rel"][i - 1][0]])
    rel = np.array([v[1:] for v in tr["rel"][s:]]); raw = np.maximum(np.minimum.accumulate(np.array([v[1:] for v in tr["raw"][s:]]), axis=0), 1e-300)
    if p in X: x = X[p]; wx = x["setup"] + x["loop"] + x["rest"]; su, one, sx = x["setup"], x["one"], x["sec"] / wx
    elif z is not None:
        q_ = e[0] if e else z; su = sum(q_[3][k] for k in SET); loop = q_[3].sum() - su; one = loop / ((it[0] if e and it else len(rel) - 1) + 1); w0 = z[2] + z[3].sum(); wx = w0 if st == "optimal" and e else math.inf; sx = (z[1] - L[0][1]) / max(w0, 1e-9)  # 反復の数の行がない記録もある (終わりは状態で決める)
        if one <= 0: continue
    else: continue
    a = A[p]; f = fin(p); opt = a["st"] == "optimal"; wa = a["w"] if opt else (math.inf if f >= TL else a["w"] * max(f, a["sec"]) / max(a["sec"], 1e-9)); sa = a["sec"] / max(a["w"], 1e-9) * (f / a["sec"] if opt and a["sec"] > 0.05 else 1)
    Q[p] = dict(f=f, wa=wa, sa=sa, wx=wx, sx=sx, su=su, one=one, rel=rel, raw=raw, n=len(rel))
def sim2(x, k0=None, every=False, ext=False, perfect=False, mul=1.0):
    need = x["su"] + 48 * x["one"]
    if x["wa"] <= need: return x["f"]
    ua, ux = need, 0.0; pay = lambda: min(TL, ua * x["sa"] + ux * x["sx"]); K = [] if k0 is None else [k for k in (range(k0, x["n"]) if every else [k0]) if k < x["n"]]; K = K[:]; T = None
    while True:
        lim = max(2 * ua, ux)
        # 内点法の番: lim まで。途中の引き直しの点で待つことがある
        while K and x["su"] + K[0] * x["one"] <= lim and x["su"] + K[0] * x["one"] < x["wx"]:
            k = K.pop(0); ux = max(ux, x["su"] + k * x["one"]); est = (x["wx"] if perfect else x["su"] + mul * pred2(x["rel"], x["raw"], k, 0) * x["one"]); T = est
            if est > max(need, ua) * (2 if every else 1):
                need = est
                if x["wa"] <= need: return min(TL, x["f"] + ux * x["sx"])
                if need == math.inf: return min(TL, 1e9)
                ua = need; lim = 2 * ua
            elif ext and est > lim: lim = est
        ux = max(ux, lim)
        if x["wx"] <= ux: ux = x["wx"]; return pay()
        ua = max(ua, 2 * ux)
        if x["wa"] <= ua: return min(TL, x["f"] + ux * x["sx"])
        if ua * x["sa"] + ux * x["sx"] > TL: return TL
def gm(F, B, s=1): return math.exp(sum(math.log((F(p) + s) / (Q[p]["f"] + s)) for p in B) / len(B))
base = {p: sim2(Q[p]) for p in Q}; act = [p for p in Q if Q[p]["wa"] > Q[p]["su"] + 48 * Q[p]["one"]]
print("机上の問題", len(Q), "うち交互に入る", len(act), "内点法が終わらない", sum(x["wx"] == math.inf for x in Q.values()))
bands = (("全部", 0, 1e9), ("速い方 1〜30 秒", 0, 30), ("30 秒超", 30, 1e9)); bst = lambda p: min(Q[p]["f"], Q[p]["wx"] * Q[p]["sx"])
V = {"今": {}, "k=8": dict(k0=8), "k=12": dict(k0=12), "k=16": dict(k0=16), "k=24": dict(k0=24), "12 から毎回 (2 倍で)": dict(k0=12, every=True), "16 から毎回": dict(k0=16, every=True), "k=16 延ばしも": dict(k0=16, ext=True), "k=16 ×1.25": dict(k0=16, mul=1.25), "k=16 が完全なら": dict(k0=16, perfect=True)}
for n, kw in V.items():
    G = {p: sim2(Q[p], **kw) for p in Q}; r = [f"{b} {gm(G.get, [p for p in Q if lo <= bst(p) < hi]):.3f} ({sum(lo <= bst(p) < hi for p in Q)})" for b, lo, hi in bands]
    ch = sorted(((G[p] + 1) / (base[p] + 1), p) for p in Q if abs(G[p] - base[p]) > 0.5); print(f"{n:18s}", " ".join(r), f"和 {sum(G.values()):.0f}", "変わる", len(ch), "| 得", *[f"{p} {base[p]:.0f}→{G[p]:.0f}" for _, p in ch[:3] if G[p] < base[p]], "| 損", *[f"{p} {base[p]:.0f}→{G[p]:.0f}" for _, p in ch[-3:] if G[p] > base[p]])
print("理想", *[f"{b} {gm(bst, [p for p in Q if lo <= bst(p) < hi]):.3f}" for b, lo, hi in bands])
# 内点法が終わった点で、クロスオーバーの手間が分かったとしたら (上限): 残りの合計に二段解法が着くまで待つ。cap: 内点法までの手間の何倍までと見るか (inf = 終わらない問題も分かる)
print("\n内点法の終わりで、後の手間が完全に分かったら")
def sim3(x, cap):
    need = x["su"] + 48 * x["one"]
    if x["wa"] <= need: return x["f"]
    ua, ux = need, 0.0; we = x["su"] + x["n"] * x["one"]; seen = False
    while True:
        lim = max(2 * ua, ux)
        if not seen and we <= lim and we < x["wx"]:
            seen = True; ux = max(ux, we); est = min(x["wx"], cap * we)
            if est > ua:
                if x["wa"] <= est: return min(TL, x["f"] + ux * x["sx"])
                if est == math.inf: return TL
                ua = est; lim = 2 * ua
        ux = max(ux, lim)
        if x["wx"] <= ux: return min(TL, ua * x["sa"] + x["wx"] * x["sx"])
        ua = max(ua, 2 * ux)
        if x["wa"] <= ua: return min(TL, x["f"] + ux * x["sx"])
        if ua * x["sa"] + ux * x["sx"] > TL: return TL
for cap in (2, 4, 8, math.inf):
    G = {p: sim3(Q[p], cap) for p in Q}; ch = sorted(((G[p] + 1) / (base[p] + 1), p) for p in Q if abs(G[p] - base[p]) > 0.5)
    print("上限", cap, *[f"{b} {gm(G.get, [p for p in Q if lo <= bst(p) < hi]):.3f}" for b, lo, hi in bands], f"和 {sum(G.values()):.0f}", *[f"{p} {base[p]:.0f}→{G[p]:.0f}" for _, p in ch])
