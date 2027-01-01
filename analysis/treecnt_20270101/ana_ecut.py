"""E の集計: python3 ana_ecut.py → ecut.txt。F = 試した両側の双対だけから作るカット (1 周、最初の 15 節)、E = 離接を作り直す 3 周 (最初の 4 節)。伸びは根の隙間に対する %。"""
import json
import numpy as np
from common import D
from probs import ALL, GROUP
R = {r["problem"]: r for r in map(json.loads, open(D / "gub_ecut.jsonl"))}; AR = ["列", "全種類", "片側", "全種類+片側"]; med = lambda v: float(np.median(v)) if len(v) else float("nan")
print(f"記録のある問題 {len(R)}、なし {[p for p in ALL if p not in R]}\n")
print("(1) 同じ分枝 (積が一番) の小さい側の伸び: カットなし → あり。『上がる節』= 1.2 倍以上かつ隙間の 0.5% 以上。『分枝の得』= 上がり分のうち、節の下界の上がりを超える分 (あり − max(なし, 節の下界の伸び)) が 0.5% 以上の節")
print("| 問題 | 群 | 節 | " + " | ".join(f"{a}: 節の下界の伸び 中央・小さい側 中央・上がる節・分枝の得の節" for a in AR) + " | カットの非零 |\n|---|---|---|" + "---|" * (len(AR) + 1)); HIT = {a: [] for a in AR}; HS = {a: [] for a in AR}; AL = {a: [] for a in AR}
for p in ALL:
    F = [e["F"] for e in R.get(p, {}).get("nodes", []) if e.get("F")]
    if not F: continue
    c = []; nz = [f["arms"]["列"]["nz"] for f in F if f["arms"].get("列")]
    for a in AR:
        g, b0, b1, up, ex = [], [], [], 0, 0
        for f in F:
            r = f["arms"].get(a)
            if not r or "b0" not in r: continue
            u, v = min(r["b0"]), min(r["b1"]); g.append(r["gain"]); b0.append(u); b1.append(v); h = v >= 1.2 * u and v - u >= .005; x = v - max(u, r["gain"]) >= .005; up += h; ex += x; AL[a].append((u, v, r["gain"], *r["b0"], *r["b1"]))
        n = len(F); c.append(f"{100*med(g):.2f}・{100*med(b0):.2f}→{100*med(b1):.2f}・{up}/{n}・{ex}/{n}" if g else "—")
        if up / n >= .2: HIT[a].append(p)
        if ex / n >= .2: HS[a].append(p)
    print(f"| {p} | {GROUP[p]} | {len(F)} | " + " | ".join(c) + f" | {np.mean(nz) if nz else 0:.0f} |")
for a in AR: nc = lambda L: sum(GROUP[p] != "対照" for p in L); print(f"\n{a}: 上がる節が 2 割以上 {len(HIT[a])} 問 (対照でない {nc(HIT[a])}) {HIT[a]}\n  分枝の得の節が 2 割以上 {len(HS[a])} 問 (対照でない {nc(HS[a])}) {HS[a]}")
print("\n(2) 片側が閉じた候補 (閉じた数 / 試した数)。両側とも閉じた数は後ろの括弧"); KS = ["列", "sum", "int", "D", "クリーク"]; print("| 問題 | 群 | " + " | ".join(KS) + " | 片側がある節 (全部・列だけ・列でない式だけ) | 片側だけの節の下界の伸び 中央・最大 |\n|---|---|" + "---|" * 7); T = {k: np.zeros(3) for k in KS}
for p in ALL:
    F = [e["F"] for e in R.get(p, {}).get("nodes", []) if e.get("F")]
    if not F: continue
    c = []
    for k in KS: v = sum(np.array(f["cnt"].get(k, [0, 0, 0])) for f in F); T[k] += v; c.append(f"{v[1]}/{v[0]} ({v[2]})" if v[0] else "—")
    o = lambda f, K: sum(f["cnt"].get(k, [0, 0])[1] for k in K) > 0; g = [f["arms"]["片側"]["gain"] for f in F if f["arms"].get("片側")]; co = [o(f, KS[:1]) for f in F]; no = [o(f, KS[1:]) for f in F]
    print(f"| {p} | {GROUP[p]} | " + " | ".join(c) + f" | {sum(x or y for x, y in zip(co, no))}・{sum(x and not y for x, y in zip(co, no))}・{sum(y and not x for x, y in zip(co, no))} / {len(F)} | " + (f"{100*med(g):.2f}・{100*max(g):.2f}" if g else "—") + " |")
print("合計: " + "、".join(f"{k} {int(v[1])}/{int(v[0])} = {100*v[1]/max(1,v[0]):.1f}% (両側 {int(v[2])})" for k, v in T.items()))
print("\n(3) 離接を作り直す 3 周 (追加の LP あり)。一番の小さい側 → 1・2・3 周の節の下界の伸び (根の節)"); print("| 問題 | 群 | 分枝の小さい側の一番 | 1 周 | 2 周 | 3 周 | 大域の形 3 周 (2〜4 節目の中央) / 節の形 |\n|---|---|---|---|---|---|---|"); M = []; ck = []; rt = []; one_ = []
for p in ALL:
    N = [e["E"] for e in R.get(p, {}).get("nodes", []) if e.get("E")]
    if not N: continue
    e = N[0]; t = [x[0] for x in e["rounds"].get("節", [])]; z = lambda i: t[min(i, len(t) - 1)] if t else 0.; gl = [(q["rounds"]["大域"][-1][0], q["rounds"]["節"][-1][0]) for q in N[1:] if q["rounds"].get("大域") and q["rounds"].get("節")]
    print(f"| {p} | {GROUP[p]} | {100*e['best']:.2f} | " + " | ".join(f"{100*z(i):.2f}" for i in range(3)) + " | " + (f"{100*med([a for a, _ in gl]):.2f} / {100*med([b for _, b in gl]):.2f}" if gl else "—") + " |")
    if z(2) > e["best"] and z(2) >= .02: M.append(p)
    for q in N:
        for s in q["single"]:
            ck += [v for k, v in s.items() if k.startswith("chk") and v is not None]; rt += [(k[-1], s[k] / s["br"]) for k in ("節1", "節2") if k in s]; one_ += [max(s.get("節1", 0), s.get("節2", 0)) / s["br"]] if "節1" in s or "節2" in s else []
print(f"\n根で 3 周の伸びが分枝 1 回を超え、かつ 2% 以上: {len(M)} 問 (対照でない {sum(GROUP[p] != '対照' for p in M)}) {M}")
print(f"検算 chk {len(ck)} 個: 最小 {min(ck):.2e}、-1e-6 未満 {sum(v < -1e-6 for v in ck)} 個"); print("1 本の伸び ÷ 小さい側: " + "、".join(f"N{k} 中央 {med([v for q, v in rt if q == k]):.3f} (0.9 以上 {100*np.mean([v >= .9 for q, v in rt if q == k]):.0f}%)" for k in "12") + f"、良い方 {med(one_):.3f} (0.9 以上 {100*np.mean([v >= .9 for v in one_]):.0f}%)、最大 {max(one_):.3f}")
print("\n(4) 全部の節をまとめて、上がり分のうち節の下界で説明できる分"); 
for a in AR: z = [(v - u, v - max(u, g)) for u, v, g, *_ in AL[a] if v - u >= .005]; print(f"{a}: 上がった節 {len(z)}/{len(AL[a])}、分枝の得の割合 (上がり分の中、中央) {100*med([y / x for x, y in z]):.0f}%、大きい側が 1.2 倍以上の節 {sum(max(r[5:]) >= 1.2 * max(r[3:5]) for r in AL[a])}")
it = [(e["F"]["it"], R[p]["nodeit"] / max(1, R[p]["done"])) for p in R for e in R[p]["nodes"] if e.get("F")]
