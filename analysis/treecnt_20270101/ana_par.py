"""平行の数え (README 1.12 節)。python3 ana_par.py [jsonl]。記録の形は gub.py の parallel"""
import json, math, sys, statistics as st, collections
import numpy as np
from probs import GROUP
F = sys.argv[1] if len(sys.argv) > 1 else "/home/user/treecnt_dump/gub_proj.jsonl"; E = 1e-6; g = lambda v: math.exp(st.mean(map(math.log, v))) if v else float("nan")
B = ("0", "〜0.3", "〜0.5", "〜0.7", "〜0.9", "〜1 未満", "1 (同じ式)"); bk = lambda c: 0 if c < 1e-9 else 6 if c > 1 - 1e-6 else next(i for i, t in enumerate((0.3, 0.5, 0.7, 0.9, 1)) if c <= t) + 1
S1 = {"罰金だけ": lambda p, c: p, "×√(1−c²)": lambda p, c: p * np.sqrt(np.maximum(1 - c * c, 0)), "×(1−c²)": lambda p, c: p * np.maximum(1 - c * c, 0), "×(1−c)": lambda p, c: p * np.maximum(1 - c, 0), "×(1+c)": lambda p, c: p * (1 + c)}
def greedy(p, C, f): # 上から順に、選んだ候補との |cos| の最大で点数を割り引いて並べる
    n = len(p); m = np.zeros(n); left = np.ones(n, bool); o = []
    for _ in range(n): s = np.where(left, p * f(m), -1); i = int(np.argmax(s)); o.append(i); left[i] = False; m = np.maximum(m, C[i])
    return o
def dedup(p, pen): # 参考: 両側の罰金が (入れ替えも含めて) 4 桁まで同じ候補は後回し
    o = np.argsort(-p, kind="stable"); a, b, seen = [], [], set()
    for i in o: k = tuple(sorted(pen[i])); (b if k in seen else a).append(i); seen.add(k)
    return a + b
O2 = {"罰金だけ": lambda p, C, pen: list(np.argsort(-p, kind="stable")), "√(1−c²)": lambda p, C, pen: greedy(p, C, lambda m: np.sqrt(np.maximum(1 - m * m, 0)) + 1e-12), "1−c²": lambda p, C, pen: greedy(p, C, lambda m: np.maximum(1 - m * m, 0) + 1e-12), "1−c": lambda p, C, pen: greedy(p, C, lambda m: np.maximum(1 - m, 0) + 1e-12), "同じ罰金を後回し": lambda p, C, pen: dedup(p, pen)}
KEYS = ("生", "列ノルム", "射影 A", "射影 B", "射影 C", "列ノルム+A", "列ノルム+B", "列ノルム+C"); MV = [0, 0, 0]; T1 = [0, 0, 0]; NP = 0; R0 = [0, 0, 0]; ERR = []; NV = 0; BYP = collections.defaultdict(lambda: [0] * 7); BK = {k: [[] for _ in B] for k in KEYS}; top = {k: [0] * 7 for k in KEYS}; PP = collections.defaultdict(lambda: collections.defaultdict(list)); H1 = collections.defaultdict(lambda: collections.defaultdict(list)); H2 = collections.defaultdict(lambda: collections.defaultdict(list)); PR = {k: [[] for _ in B] for k in KEYS}; same = {k: [0] * 7 for k in KEYS}; nn = {}
for r in map(json.loads, open(F)):
    P = r["problem"]; q = r.get("par")
    if not q: print("なし", P, r.get("err")); continue
    nn[P] = len(q)
    for d, V, tris, err, cnt in q:
        if len(V) < 5: continue
        pen = np.array([v[1:3] for v in V]); ga = np.array([v[3:5] for v in V]); p = np.sqrt(np.maximum(pen, E).prod(axis=1)); y = np.sqrt(np.maximum(ga, E).prod(axis=1))
        if y.max() < 5e-3: continue # どの候補も隙間の 0.5% も動かない節は除く
        hit = y >= 0.9 * y.max(); n = len(V); iu = np.triu_indices(n, 1); tris = np.array(tris); ERR.append(err); NV += n; NP += len(iu[0])
        for i in range(3): MV[i] += int((np.abs(tris[2 + i] - tris[0]) >= 10).sum()); T1[i] += int(((tris[2 + i] >= 100) & (tris[0] < 100)).sum()); R0[i] += sum(v[7][i] < 1e-6 for v in V); BYP[P][i] += int((np.abs(tris[2 + i] - tris[0]) >= 10).sum()); BYP[P][3 + i] += int(((tris[2 + i] >= 100) & (tris[0] < 100)).sum())
        BYP[P][6] += len(iu[0])
        fst = lambda o: next(i for i, j in enumerate(o) if hit[j]) + 1
        for k in ("罰金だけ", "同じ罰金を後回し"): H2[k][P].append(fst(O2[k](p, None, pen)))
        for z, k in enumerate(KEYS):
            C = np.eye(n); C[iu] = tris[z] / 100; C = np.maximum(C, C.T)
            for s in ("√(1−c²)", "1−c²"): H2[k + " " + s][P].append(fst(O2[s](p, C, pen)))
        ly = np.log(y); a, b = iu; sg = np.sort(ga, axis=1)
        dy = np.abs(ly[a] - ly[b]); sm = (np.abs(sg[a] - sg[b]) <= 1e-3 * np.maximum(sg[a], 1e-6)).all(axis=1); BI = np.array([bk(c / 100) if c < 100 else 6 for c in range(101)])
        for z, k in enumerate(KEYS[:5]):
            t = BI[tris[z]]
            for i in range(7): PR[k][i].append(dy[t == i]); same[k][i] += int(sm[t == i].sum())
        if d == 0: continue
        w = int(np.argmax(y)); lr = np.log(y / p)
        for z, k in enumerate(KEYS):
            c = np.array([v[5][z] for v in V]); t = [bk(e) for e in c]; top[k][t[w]] += 1
            for i in range(n): BK[k][t[i]].append((y[i] / y.max(), y[i] / p[i], y[i]))
            if np.ptp(c) > 1e-6: PP[P][k].append(float(np.corrcoef(c.argsort().argsort(), lr.argsort().argsort())[0, 1])); PP[P]["y" + k].append(float(np.corrcoef(c.argsort().argsort(), ly.argsort().argsort())[0, 1]))
            for s, f in S1.items(): H1[k, s][P].append(bool(hit[int(np.argmax(f(p, c)))]))
print("問題", len(nn), "節", sum(nn.values()), nn)
print(f"\n射影: 組 {NP}、候補 {NV}、射影の残りの誤差の最大 {max(ERR):.1e}\n| 包 | 生から 0.1 以上動いた組 % | 生は 1 未満で射影が 1 (100 倍して丸め) の組 % | 射影が 0 の候補 |\n|---|---|---|---|")
for i in range(3): print(f"| {'ABC'[i]} | {100 * MV[i] / NP:.1f} | {100 * T1[i] / NP:.2f} | {R0[i]} |")
print("問題ごと (0.1 以上動いた % A・B・C / 射影で 1 になった % A・B・C):", {P: "・".join(f"{100 * x / v[6]:.1f}" for x in v[:3]) + " / " + "・".join(f"{100 * x / v[6]:.1f}" for x in v[3:6]) for P, v in BYP.items() if max(v[:6])})
print("\n(1) 道の式との |cos| の区分ごと (根を除く)")
for k in KEYS:
    print(f"\n{k}\n| 区分 | 候補の数 | 実測 (隙間の %) 25・50・75% 点 | 実測÷その節の一番 の中央値 | 実測÷罰金 の中央値 | 一番になった割合 % | 候補に占める割合 % |\n" + "|---" * 7 + "|"); N = sum(map(len, BK[k]))
    for i, v in enumerate(BK[k]):
        if v: e = np.array(v); q = np.percentile(100 * e[:, 2], (25, 50, 75)); print(f"| {B[i]} | {len(v)} | {q[0]:.2f}・{q[1]:.2f}・{q[2]:.2f} | {np.median(e[:, 0]):.3f} | {np.median(e[:, 1]):.2f} | {100 * top[k][i] / sum(top[k]):.1f} | {100 * len(v) / N:.1f} |")
print("\n節の中での順位相関の平均: |cos| (生) と 実測÷罰金 / 実測 (問題ごと。負なら平行が悪い、正なら良い)")
for P, v in sorted(PP.items(), key=lambda e: st.mean(e[1]["生"] or [0])): print(f"  {P} ({GROUP[P]}) {st.mean(v['生']):+.2f} / {st.mean(v['y生']):+.2f}  節 {len(v['生'])}" if v["生"] else f"  {P} —")
print("\n1 本目の当たり % (一番の 9 割以上。節まとめて / 問題ごとの平均の平均)\n| 点数 | " + " | ".join(KEYS) + " |\n|---|---|---|---|"); po = lambda D: 100 * st.mean(x for v in D.values() for x in v); pm = lambda D: 100 * st.mean(st.mean(v) for v in D.values())
for s in S1: print(f"| {s} | " + " | ".join(f"{po(H1[k, s]):.1f} / {pm(H1[k, s]):.1f}" for k in KEYS) + " |")
b = H1["生", "罰金だけ"]
for k in KEYS:
  c = H1[k, "×√(1−c²)"]; df = {P: 100 * (st.mean(c[P]) - st.mean(b[P])) for P in b};  print(k, "√(1−c²) で 5 ポイント以上 上がる:", {P: round(v) for P, v in df.items() if v >= 5}, "下がる:", {P: round(v) for P, v in df.items() if v <= -5})
  up = pm(c) - pm(b); print(f"   線 (1) 5 ポイント以上: 問題の平均 {up:+.1f}、節まとめて {po(c) - po(b):+.1f} → {'届いた' if min(up, po(c) - po(b)) >= 5 else '届かない'}")
for k in KEYS[:5]:
  print(f"\n(2) {k}: 候補どうしの |cos| の区分ごとの、実測の違い |ln(実測 i ÷ 実測 j)|\n| 区分 | 組の数 | 中央値 | 1 割以内の割合 % | 両側とも 0.1% まで同じ割合 % |\n|---|---|---|---|---|")
  for i, v in enumerate(PR[k]):
    v = np.concatenate(v)
    if len(v): print(f"| {B[i]} | {len(v)} | {np.median(v):.2f} | {100 * (v <= 0.1054).mean():.0f} | {100 * same[k][i] / len(v):.1f} |")
print("\n当たりまでの本数\n| 並べ方 | 8 割の節で当たる本数 (節まとめて) | 問題を同じ重さで | k=1・5・10・20 の当たり % (問題の平均) | 9 割 |\n|---|---|---|---|---|"); need = {}
for k, D in H2.items():
    al = [x for v in D.values() for x in v]; cm = lambda K, f: f(K); pe = lambda K: st.mean(st.mean(x <= K for x in v) for v in D.values()); pl = lambda K: st.mean(x <= K for x in al); fk = lambda f, t: next((K for K in range(1, 41) if f(K) >= t), 41); need[k] = (fk(pl, 0.8), fk(pe, 0.8)); print(f"| {k} | {need[k][0]} | {need[k][1]} | " + "・".join(f"{100 * pe(K):.0f}" for K in (1, 5, 10, 20)) + f" | {fk(pl, 0.9)}・{fk(pe, 0.9)} |")
a = need["罰金だけ"]
for k in KEYS: b = need[k + " √(1−c²)"]; print("線 (2) 3 割以上減:", k, a, "→", b, "届いた" if all(y <= 0.7 * x for x, y in zip(a, b)) else "届かない")
