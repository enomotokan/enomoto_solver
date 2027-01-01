"""丸めが損をする訳 (README 1.15 節)。python3 ana_rwhy.py"""
import json, math, collections, statistics as st, os
pr = lambda g: math.sqrt(max(g[0], 1e-6) * max(g[1], 1e-6)); gm = lambda v: math.exp(st.mean(map(math.log, v))) if v else float("nan"); BAD = ("mas74", "mik-250-20-75-4", "gen-ip054", "gen-ip002")
two = lambda L: math.sqrt(math.prod(max(s[0] + (pr(s[3]) if s[3] else 0), 1e-6) for s in L)); mn = lambda L: min(s[0] + v for s in L for v in (s[3] or [0, 0]))
print("丸めの一番 (丸) と元の種類の一番 (元) を同じ節で。比は 丸÷元 の幾何平均\n| 問題 | 節 | 1 段の積 | 積の 2 段版 | 2 段先の下界 丸の勝ち・分け・負け | 子の一番の伸び | 1 段で丸が勝つ節での 2 段版の比 (節) | 縮んだ列 % 丸 / 元 | 固定された列 % 丸 / 元 | 片側が消える節 % 丸 / 元 | 元の一番が 40 本の外 % | そのうち丸にも勝つ % |\n" + "|---" * 12 + "|")
for r in map(json.loads, open("gub_tree_rwhy.jsonl")):
    W = r.get("why2") or []
    if not W: print("|", r["problem"], "| 0 |"); continue
    a = [pr(w[3][1]) / pr(w[4][1]) for w in W]; b = [two(w[3][2]) / two(w[4][2]) for w in W]; c = collections.Counter(); ch, S, Fx, C1 = [], ([], []), ([], []), [0, 0]
    for w in W:
        x, y = mn(w[3][2]), mn(w[4][2]); c[0 if abs(x - y) <= 0.01 * max(x, y, 1e-6) else 1 if x > y else -1] += 1; k = [[s for s in w[i][2] if s[3]] for i in (3, 4)]
        if k[0] and k[1]: ch.append(gm([pr(s[3]) for s in k[0]]) / gm([pr(s[3]) for s in k[1]]))
        for i in (0, 1): C1[i] += len(k[i]) < 2; S[i].extend(100 * s[5][0] / max(1, s[5][3]) for s in k[i]); Fx[i].extend(100 * s[5][1] / max(1, s[5][3]) for s in k[i])
    w1 = [q for q, p in zip(b, a) if p > 1]; o = [w for w in W if w[5]]; m = lambda v: f"{st.mean(v):.1f}" if v else "—"; p = r["problem"]
    print(f"| {'**' + p + '** (損)' if p in BAD else p} | {len(W)} | {gm(a):.2f} | {gm(b):.2f} | {c[1]}・{c[0]}・{c[-1]} | {gm(ch):.2f} | {gm(w1):.2f} ({len(w1)}) | {m(S[0])} / {m(S[1])} | {m(Fx[0])} / {m(Fx[1])} | {100 * C1[0] / len(W):.0f} / {100 * C1[1] / len(W):.0f} | {100 * len(o) / len(W):.0f} | {100 * sum(pr(w[4][1]) > pr(w[3][1]) for w in o) / max(1, len(o)):.0f} |")
if os.path.exists("gub_tree_rfix.jsonl"):
    need = lambda c, t: next(i for i, v in enumerate(c) if v >= t - 1e-9); R = collections.defaultdict(dict); A = ["MIX:r", "MIX:r:h", "MIX:L", "MIX:r:L", "MIX:r:P"]; N = ["丸め入り", "丸めと半々", "2 段版 (丸めなし)", "丸め + 2 段版", "丸め + φ"]; G = collections.defaultdict(list)
    def eff(r):
        s = 0; o = []
        for v in r["deep"]: s += (v[3] + v[4]) * v[5]; o.append(s)
        return o
    for r in map(json.loads, open("gub_tree_rfix.jsonl")):
        if r.get("curve"): R[r["problem"], r["seed"]][r["arm"]] = r
    print("\n小さな木: 全種類 (MIX) を 1 とした、同じ下界までの節の比 (種 1・2)。2 段先を見る LP の手間はここに入っていない\n| 問題 | " + " | ".join(N) + " |\n" + "|---" * 6 + "|")
    for p in dict.fromkeys(k[0] for k in R):
        row = []
        for a in A:
            v = []
            for s in (1, 2):
                d = R.get((p, s), {})
                if "MIX" in d and a in d:
                    t = min(d["MIX"]["curve"][-1], d[a]["curve"][-1])
                    if t > 1e-4: v.append((need(d[a]["curve"], t) + 1) / (need(d["MIX"]["curve"], t) + 1))
            row.append("・".join(f"{x:.2f}" for x in v) or "—")
            if v: G[a, p in BAD].append(gm(v)); G[a, None].append(gm(v))
        print(f"| {'**' + p + '**' if p in BAD else p} | " + " | ".join(row) + " |")
    for k, nm in ((True, "損の 4 問"), (False, "ほかの 8 問"), (None, "全部")): print(f"| 幾何平均 {nm} | " + " | ".join(f"{gm(G[a, k]):.2f}" for a in A) + " |")
