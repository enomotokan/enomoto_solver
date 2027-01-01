"""目的と平行な式の集計 (README 1.13 節)。python3 ana_obj.py [jsonl]。平行 = |cos| >= 0.5"""
import json, math, sys, statistics as st, collections
from probs import GROUP
F = sys.argv[1] if len(sys.argv) > 1 else "/home/user/treecnt_dump/gub_proj.jsonl"; pr = lambda g: math.sqrt(max(g[0], 1e-6) * max(g[1], 1e-6)); gm = lambda v: math.exp(st.mean(map(math.log, v))) if v else float("nan")
def phi(g):
    g = [max(v, 1e-6) for v in g]; a, b = 0.0, 1.0
    while sum(math.exp(-b * v) for v in g) > 1: b *= 2
    for _ in range(50): m = (a + b) / 2; a, b = (m, b) if sum(math.exp(-m * v) for v in g) > 1 else (a, m)
    return b
R = [r for r in map(json.loads, open(F)) if r.get("obj")]; MS = (("目的 (整数の列)", lambda o: o[0]), ("目的 (連続も込み)", lambda o: o[1]), ("目的か被約費用の大きい方", lambda o: max(o[0], o[2])), ("射影 A", lambda o: o[3]), ("射影 B", lambda o: o[4]), ("射影 C", lambda o: o[5]))
print("問題", len(R), "節", sum(len(r["obj"]) for r in R)); B = (0.1, 0.3, 0.5, 0.7, 0.9, 1 - 1e-6, 2); BN = ("〜0.1", "〜0.3", "〜0.5", "〜0.7", "〜0.9", "〜1 未満", "1 (目的そのもの)")
bk = lambda c: next(i for i, t in enumerate(B) if c < t)
for nm, f in MS:
    K = [[] for _ in B]; A = [0] * 7; W = [0] * 7
    for r in R:
        for o in r["obj"]:
            if pr(o[5]) < 5e-3: continue
            W[bk(f(o[6]))] += 1
            for e in o[9]: A[bk(f(e[3:9]))] += 1
        for o in r["obj"]:
            if o[1] is None: continue
            p = r["obj"][o[1][0]]; y = pr(p[5])
            if y >= 5e-3: K[bk(f(p[6]))].append((y, p[5][o[1][1]], pr(o[5]) / y, o[3] - p[3], o[4] / max(1, p[4]), pr(o[5]), r["problem"], o[3]))
    print(f"\n(1)(2) {nm}との |cos| の区分\n| 区分 | 候補 % | 選ばれた % | 子の節の数 | 1 段の伸び (積の根、%) | 子の一番の伸び % | 子÷親 の中央値 | 子で被約費用 0 の割合 (平均)・親との差 | 分数の数 子÷親 |\n" + "|---" * 9 + "|")
    for i, v in enumerate(K): print(f"| {BN[i]} | {100 * A[i] / max(1, sum(A)):.1f} | {100 * W[i] / max(1, sum(W)):.1f} | {len(v)} | " + (f"{100 * st.median(e[0] for e in v):.2f} | {100 * st.median(e[5] for e in v):.2f} | {st.median(e[2] for e in v):.2f} | {st.mean(e[7] for e in v):.3f}・{st.mean(e[3] for e in v):+.4f} | {st.median(e[4] for e in v):.2f} |" if v else "— | — | — | — | — |"))
    hi = [e for v in K[3:6] for e in v]; lo = [e for v in K[:3] for e in v]; D = collections.defaultdict(list); fl = collections.defaultdict(list)
    for e in hi: # 同じ問題で、1 段の伸び (積の根) もその側の伸びも 1.28 倍以内の節と組にする
        m = [x for x in lo if x[6] == e[6] and abs(math.log(x[0] / e[0])) <= 0.25 and abs(math.log(max(x[1], 1e-5) / max(e[1], 1e-5))) <= 0.25]
        if m: D[e[6]].append(math.log(e[5] / gm([x[5] for x in m]))); fl[e[6]].append(e[7] - st.mean(x[7] for x in m))
    if D: q = {p: round(math.exp(st.mean(v)), 2) for p, v in D.items()}; a = math.exp(st.mean(x for v in D.values() for x in v)); print(f"1 段の伸びをそろえた 子の一番の伸び 平行÷平行でない: 節まとめて {a:.2f} ({sum(map(len, D.values()))} 節)、問題の幾何平均 {gm(list(q.values())):.2f} ({len(q)} 問)、平らさの差 {st.mean(x for v in fl.values() for x in v):+.4f}\n  {q}")
for nm in ("係数", "係数か被約費用", "射影A", "射影B", "射影C"):
    print(f"\n(3) 同じ節での 2 段先 (平行の測り方: {nm}。平行でない方の勝ち %、1% 以内は引き分け)"); C = collections.Counter(); Z = []; PB = collections.defaultdict(list)
    for r in R:
        for p in r["pair"]:
            if nm not in p[2]: continue
            a, b = (p[3][str(q_)] for q_ in p[2][nm])
            lv = lambda c: [s[0] + g for s in c[3] for g in (s[3] or [0.0, 0.0])]; x, y = lv(a), lv(b); w = lambda u, v: 0 if abs(u - v) <= 0.01 * max(u, v, 1e-6) else 1 if v > u else -1
            one = pr(b[1]) / pr(a[1]); c = {"下界 (4 つの最小)": w(min(x), min(y)), "木の大きさ φ": w(1 / phi(x), 1 / phi(y)), "1 段の積": w(pr(a[1]), pr(b[1])), "1 段の小さい側": w(min(a[1]), min(b[1]))}; PB[r["problem"]].append(c["下界 (4 つの最小)"])
            for k, v in c.items(): C[k, v] += 1
            if abs(math.log(one)) <= 0.25: C["下界、1 段の積が 1.28 倍以内の節だけ", c["下界 (4 つの最小)"]] += 1; C["φ、1 段の積が 1.28 倍以内の節だけ", c["木の大きさ φ"]] += 1
            ca, cb = ([s for s in z[3] if s[1] is not None] for z in (a, b))
            if ca and cb: Z.append((gm([pr(s[3]) for s in ca]) / gm([pr(s[3]) for s in cb]), st.mean(s[1] for s in ca) - st.mean(s[1] for s in cb)))
    for k in dict.fromkeys(k for k, _ in C): u, d, l = C[k, 1], C[k, 0], C[k, -1]; print(f"  {k}: 平行でない方の勝ち {u}・引き分け {d}・負け {l} → {100 * u / max(1, u + l):.0f}%")
    if Z: print(f"  節 {sum(map(len, PB.values()))} ({len(PB)} 問)。子の一番の伸び 平行÷平行でない: 中央値 {st.median(z[0] for z in Z):.2f}、平らさの差の平均 {st.mean(z[1] for z in Z):+.4f}\n  問題ごと (勝ち・分け・負け):", {p: f"{v.count(1)}・{v.count(0)}・{v.count(-1)}" for p, v in PB.items()})
print("\n(4) 切り上げだけで得られる分\n| 問題 | 目的の刻み | 節 | 切り上げの分 (中央値、隙間の %) | 目的そのものの候補 (延べ) | 選ばれた数 | そのときの 1 段の伸び・切り上げの分 (中央値 %) |\n" + "|---" * 7 + "|")
for r in R:
    o = r["obj"]; c = sum(e[3] >= 1 - 1e-6 for v in o for e in v[9]); w = [v for v in o if v[6][0] >= 1 - 1e-6]
    if r["og"] or c: print(f"| {r['problem']} | {r['og']} | {len(o)} | " + (f"{100 * st.median(v[8] for v in o):.1f}" if r["og"] else "—") + f" | {c} | {len(w)} | " + (f"{100 * st.median(pr(v[5]) for v in w):.1f}・" + (f"{100 * st.median(v[8] for v in w):.1f}" if r["og"] else "—") if w else "—") + " |")
q = [(v, r["problem"]) for r in R for v in r["obj"] if max(v[5]) >= 1 - 1e-9]; print("選ばれた式の片側が打ち切り値で消える節:", len(q), dict(collections.Counter(p for _, p in q)))
s = next((r for r in R if r["problem"] == "supportcase42"), None)
if s: print("\nsupportcase42 の最初の 6 節 [深さ, 位置, 平らさ, 分数, 1 段の伸び, |cos| 3 つ, 種類]"); [print(" ", o[0], round(o[2], 4), *o[3:5], [round(v, 4) for v in o[5]], o[6], o[7]) for o in s["obj"][:6]]
