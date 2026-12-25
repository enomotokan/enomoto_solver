"""延長の速さ (下界の上がり ÷ 秒) と、既定の解探し・木の速さ (同じ目的値の単位、|最適値| で割る。1/1000 秒) を並べる。python3 ratecmp.py <ログの場所> <res,...>
延長 = n の (カットの終わりの下界 − 既定のカットの終わりの下界) ÷ 秒の差。解探し = 既定の 1 回目の根の解探しでの解の改善 ÷ 秒。木 = 既定の、根の解探しの後の (解 + 下界) の改善 ÷ 残り秒。
残り判定 = n の延長の始めで「既定の解探し 1 回分 H + 次のラウンド」が残り時間に収まるか。"""
import sys, io, contextlib, gzip, json, glob, os
with contextlib.redirect_stdout(io.StringIO()): exec(open("incsrc.py").read())
def cs(t, p, s):
    f = next(q for q in (Path(sys.argv[1]) / f"{t}_{p}_ours_s{s}.log.gz", Path(sys.argv[1]) / f"{t}_{p}_ours.log.gz") if q.exists())
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("CUTSTOP") and '"bg":false' in l and '"restarts":0' in l: return json.loads(l[8:])
sg = lambda a, b: "同" if abs(a - b) <= max(1e-6, .01 * max(a, b)) else ("良" if b < a else "悪")
print("| 問題 | 種 | 下界・解 (n) | 延長 | 解探し | 木 | 延長 > 解探し | 延長 > 木 | 解探し 1 回 H (秒) |\n|---|---|---|---|---|---|---|---|---|"); T = Counter()
for (p, s), x in sorted(D.items()):
    if not {"tn_d", "tn_n"} <= set(x) or (solu.get(p) or {}).get("value") is None: continue
    v = float(solu[p]["value"]); d, n = x["tn_d"], x["tn_n"]
    if None in (d.get("objective"), n.get("objective"), d.get("bound"), n.get("bound")): continue
    a, b = cs("tn_d", p, s), cs("tn_n", p, s)
    if not a or not b or b["t"] - a["t"] < 5 or a["reason"] != "time_cap": continue
    N = max(1, abs(v)); R = read("tn_d", p, s, d["objective"], v)
    if R["tree0"] is None: continue
    g0 = R["a"][-1][1] if R["a"] else None; g1 = (R["b"] or R["a"] or [(0, None)])[-1][1]
    ext = abs(b["obj1"] - a["obj1"]) / N / (b["t"] - a["t"]) * 1e3; H = R["tree0"] - a["t"]
    heu = None if g0 is None else (g0 - g1) / max(H, .1) * 1e3
    go = abs(float(d["objective"]) - v) / N; off = abs(float(d["bound"]) - v) / N; bn = abs(float(n["bound"]) - v) / N; no = abs(float(n["objective"]) - v) / N
    z = 1 if x["tn_d"].get("root_bound") is None else 0
    tree = max(0, (g1 - go) + max(0, abs(float(d["root_bound"]) - v) / N - off)) / (300 - R["tree0"]) * 1e3
    B, O = sg(off, bn), sg(go, no); q = "—" if heu is None else ("○" if ext > heu else "×"); w = "○" if ext > tree else "×"; T[B, O, q, w] += 1
    print(f"| {p} | {s} | {B}・{O} | {ext:.3g} | {'—' if heu is None else f'{heu:.3g}'} | {tree:.3g} | {q} | {w} | {H:.0f} |")
print("\n(下界, 解, 延長>解探し, 延長>木):"); [print(k, c) for k, c in sorted(T.items())]
