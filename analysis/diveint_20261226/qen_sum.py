"""SUBA_STOP=en と既定を P58 の 3 通り (×1・q1・q2) で比べる。python3 qen_sum.py res.jsonl [作業表の出力先 (4T の q1)]
比は en / 既定、(秒+10) の幾何平均 (時間切れは上限の秒)、95% は問題ごとに 10000 回引き直した bootstrap (種 1、../frac_20261226/qstd.py と同じ)。
働いた = ログで外側より悪い解を数えた打ち切り (既定の worse true) か noimp の停止 (en) がある、または両方解けてノード数が違う。
働かない組は比 1 と置く。"""
import gzip, json, math, random, sys
from pathlib import Path
L = Path(__file__).resolve().parent / "../removeC_20261224/logs"
R = {}
for r in map(json.loads, open(sys.argv[1])): R[r["tag"], r["problem"]] = r
D, E = sorted({t for t, _ in R})
assert D.endswith("def") and E.endswith("en")
ok = lambda r: r["result"]["status"] in ("optimal", "Optimal")
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
def log(t, p): return gzip.open(L / f"{t}_{p}_s1.log.gz", "rt", errors="replace").read()
def acted(p):
    w = any("SUBAE_DIAG" in l and "worse true" in l for l in log(D, p).splitlines()); n = "stop (noimp)" in log(E, p)
    a, b = R[D, p], R[E, p]
    return (w, n, ok(a) and ok(b) and a["result"]["nodes"] != b["result"]["nodes"])
def ratio(ps, act):
    g = {}
    for p in ps: g.setdefault(p.split("__")[0], []).append(math.log((sec(R[E, p]) + 10) / (sec(R[D, p]) + 10)) if act[p] else 0.0)
    ks = sorted(g); n = sum(map(len, g.values())); rnd = random.Random(1); bs = []
    for _ in range(10000):
        s = [x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s) / len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v) / n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] n={n}"
ps = sorted(p for t, p in R if t == D and (E, p) in R)
print("異常終了:", [k for k, r in R.items() if r["result"]["status"] in ("crash", "error")])
A = {p: acted(p) for p in ps}; act = {p: any(a) for p, a in A.items()}
print("印はないのに道筋が違う:", [p for p in ps if A[p] == (False, False, True)])
V = lambda p: p.split("__")[1] if "__" in p else "×1"
for v in ["×1", "q1", "q2", "3 通り"]:
    q = [p for p in ps if v == "3 通り" or V(p) == v]
    if not q: continue
    w = [p for p in q if act[p]]
    print(f"{v}: {ratio(q, act)} 働いた {len(w)} 働いた題だけ {ratio(w, act)} 解けた {sum(ok(R[D, p]) for p in q)}→{sum(ok(R[E, p]) for p in q)}")
print("解けた・解けないが替わった:", [(p, "既定だけ" if ok(R[D, p]) else "en だけ") for p in ps if ok(R[D, p]) != ok(R[E, p])])
print("目的値の食い違い:", [(p, R[D, p]["result"]["objective"], R[E, p]["result"]["objective"]) for p in ps if ok(R[D, p]) and ok(R[E, p])
      and abs(R[D, p]["result"]["objective"] - R[E, p]["result"]["objective"]) > 1e-6 * max(1, abs(R[D, p]["result"]["objective"]))])
bad = []
for p in ps:  # 片方が時間切れでも、解は相手の最適値・下界と矛盾しないか (目的の向きは解と下界の大小で決める)
    for a, b in ((D, E), (E, D)):
        x, y = R[a, p]["result"], R[b, p]["result"]
        if ok(R[a, p]) and not ok(R[b, p]) and y.get("objective") is not None and y.get("bound") is not None:
            t = 1e-6 * max(1, abs(x["objective"])); lo, hi = sorted((y["bound"], y["objective"]))
            if math.isfinite(lo) and math.isfinite(hi) and not lo - t <= x["objective"] <= hi + t: bad.append((p, b, x["objective"], y["objective"], y["bound"]))
print("最適値が相手の解と下界の間にない:", bad)
print("\n働いた題 (en/既定 の秒、比の大きい順)")
for p in sorted((p for p in ps if act[p]), key=lambda p: -(sec(R[E, p]) + 10) / (sec(R[D, p]) + 10)):
    f = lambda t: f"{sec(R[t, p]):.1f}{'' if ok(R[t, p]) else '*'}"
    print(f"  {p}: {f(E)} / {f(D)} = {(sec(R[E, p]) + 10) / (sec(R[D, p]) + 10):.3f}  worse={A[p][0]} noimp={A[p][1]}")
if len(sys.argv) > 2:
    js = []
    for i, p in enumerate(p for p in ps if act[p] and V(p) == "q1"):
        env = {"THREADS": 4, "ENOMOTO_MIP_SUBAE_DIAG": "1", "ENOMOTO_MIP_DEBUG_SUBMIP_STOP": "1"}
        two = [[p, 1, 120, "qen4_def", env], [p, 1, 120, "qen4_en", {**env, "ENOMOTO_MIP_SUBA_STOP": "en"}]]
        js += two if i % 2 else two[::-1]
    json.dump(js, open(sys.argv[2], "w"), ensure_ascii=False, indent=0); print("作業表", len(js), "走")
