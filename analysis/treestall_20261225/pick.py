"""横並び (sidebyside_20261224) の 4T で両方時間切れかつ HiGHS の下界の方が良い問題の一覧と、無作為の 3 問 (走らせる前に固定)。
良い = 最適値との相対差の差が、大きい方の 1% 超。指定の 5 問・指定の 2 問 (savsched1・supportcase22) は除いて選ぶ。"""
import contextlib, io, json, os, random
from pathlib import Path
D = Path(__file__).resolve().parent; S = D.parent / "sidebyside_20261224"
src = (S / "summ.py").read_text().split("def ratio")[0]
with contextlib.redirect_stdout(io.StringIO()): exec(compile(src, str(S / "summ.py"), "exec"), g := {"__file__": str(S / "summ.py")})
G, st, num, SOLU = g["G"], g["st"], g["num"], g["SOLU"]
FIX = ["bab6", "neos-3656078-kumeu", "neos-4532248-waihi", "neos-4954672-berkel", "netdiversion", "savsched1", "supportcase22"]
L = []
for p, (b, r) in G.items():
    d, h = r["def_t4"], r["highs_t4"]; o = (SOLU.get(p) or {}).get("value")
    if st(d) != "time_limit" or st(h) != "time_limit" or o is None: continue
    f = lambda x: abs(o - x) / max(1, abs(o)) if x is not None else 1e99
    a, c = f(num(d["result"].get("bound"))), f(num(h["result"].get("bound")))
    if a - c > max(1e-6, .01 * max(a, c)): L.append((a - c, p, a, c, d["result"].get("root_bound"), d["result"]["bound"], h["result"]["bound"], d["result"]["nodes"], h["result"]["nodes"]))
    elif p in FIX: print("※ 負けではない:", p, a, c)
L.sort(reverse=True); print("負け", len(L))
for x in L: print(f"{x[1]:32s} g当 {x[2]:.4g} gH {x[3]:.4g} 根 {x[4]} 終わり {x[5]:.8g} H {x[6]:.8g} ノード {x[7]}/{x[8]}")
pool = sorted(x[1] for x in L if x[1] not in FIX)
print("無作為の 3 問:", random.Random(20261225).sample(pool, 3), "母数", len(pool))
for p in FIX: print(p, p in G)
