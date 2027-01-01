"""クリーク (clq)・D (dis)・全種類 (mix) の集計: python3 ana_mix.py <clq|dis|mix> [jsonl]。見方は README 0 節。"""
import json, math, statistics as st, sys
from common import D
from probs import ALL, GROUP
md = sys.argv[1]; F = sys.argv[2] if len(sys.argv) > 2 else D / f"gub_{md}.jsonl"; R = {r["problem"]: r for r in map(json.loads, open(F)) if r.get("nodes")}; e0 = 1e-6
P = lambda a, b: math.sqrt(max(a, e0) * max(b, e0)); med = lambda v: f"{100 * st.median(v):.2f}" if v else "—"; pc = lambda a, b: f"{100 * a / b:.0f}%" if b else "—"
def spear(a, b):
    def rank(v):
        o = sorted(range(len(v)), key=lambda i: v[i]); r = [0.0] * len(v); i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]: j += 1
            for t in range(i, j + 1): r[o[t]] = (i + j) / 2
            i = j + 1
        return r
    x, y = rank(a), rank(b); mx, my = st.mean(x), st.mean(y); s = math.sqrt(sum((v - mx) ** 2 for v in x) * sum((v - my) ** 2 for v in y)); return sum((u - mx) * (v - my) for u, v in zip(x, y)) / s if s else None
if md == "clq":
    print("| 問題 | 群 | 節 | 和が分数のクリークがある節 | そのクリークの割合 | 小さい側 1 列 / 全体の和 / 半分 (和が分数の節、中央値 %) | 本命の小さい側: 和 1 / 和 1 未満 | 行だけ / 新しく増えた分 | 当たりの節 (本命) | うち行だけでは当たらない | t が最小の形 (本命/重なり/3 つ) |\n|---|---|---|---|---|---|---|---|---|---|---|"); OR = {}; hit = []
    for p in ALL:
        if p not in R: continue
        N = R[p]["nodes"]; fr_ = [v for v in N if v["nfrac"][0]]; m = lambda e: min(e["g"][:2]); S = lambda e: P(*e["g"][:2]); a = b = c = 0; w = [0, 0, 0]; L = [[], [], []]; T = [[], []]; G = [[], []]
        for v in N:
            Q = v["clq"]
            if not Q: continue
            x = max(Q, key=S); h_ = lambda e: m(e) >= 0.005 and m(e) >= 1.5 * min(v["c"]); a += h_(x); ro = [e for e in Q if e["src"] == "行"]; nw = [e for e in Q if e["src"] != "行"]; b += h_(x) and not (ro and h_(max(ro, key=S)))
            for k, q in ((0, ro), (1, nw)): q and G[k].append(m(max(q, key=S)))
            for k, q in ((0, [e for e in Q if e["T"] >= 1 - 1e-6]), (1, [e for e in Q if e["T"] < 1 - 1e-6])): q and T[k].append(m(max(q, key=S)))
            f = [min(e["phi"][0] for e in Q), min(e["phi"][2] for e in Q), min(e["phi"][3] for e in Q)]; w[f.index(min(f))] += 1
            al = [e for e in Q if "全体" in e["nm"]]; hf = [e for e in Q if "全体" not in e["nm"]]
            if al: L[0].append(min(v["c"])); L[1].append(m(max(al, key=S))); hf and L[2].append(m(max(hf, key=S)))
            by = {}
            for e in Q: by.setdefault(e["id"], []).append(e)
            for q in by.values(): # 割り方: クリークごとに、その割り方が一番の 9 割以上か
                t = max(map(S, q))
                if t < 2e-5 or len(q) < 2: continue
                n_ = max(q, key=lambda e: min(e["pr"]))
                for e in q:
                    for k in e["nm"]: o = OR.setdefault(k, [0, 0]); o[1] += 1; o[0] += S(e) >= 0.9 * t
                o = OR.setdefault("伝播の本数", [0, 0]); o[1] += 1; o[0] += S(n_) >= 0.9 * t
        if a >= 0.2 * len(N) and len(N) >= 5: hit.append(p)
        print(f"| {p} | {GROUP[p]} | {len(N)} | {pc(len(fr_), len(N))} | {pc(sum(v['nfrac'][0] for v in N), sum(v['nfrac'][1] for v in N))} | {' / '.join(map(med, L))} | {' / '.join(map(med, T))} | {' / '.join(map(med, G))} | {pc(a, len(N))} | {b} | {'/'.join(map(str, w))} |")
    print("\n当たりの節が 2 割以上:", len(hit), hit); print("割り方ごとの、そのクリークで一番の 9 割以上になる割合:", {k: f"{100 * a / b:.0f}% ({b})" for k, (a, b) in sorted(OR.items(), key=lambda t: -t[1][0] / t[1][1])})
if md == "dis":
    print("| 問題 | 群 | 節 | D の数 (中央値) | 小さい側 1 列 / 組 / D (最良、中央値 %) | 当たりの節 (D) | 深さの順位と伸びの相関 (中央値) | 最良の D の深さの順位 (中央値) | LP の反復 列 / 組 / D |\n|---|---|---|---|---|---|---|---|---|"); hit = []
    for p in ALL:
        if p not in R: continue
        N = [v for v in R[p]["nodes"] if v.get("dis")]
        if not N: print(f"| {p} | {GROUP[p]} | {len(R[p]['nodes'])} | 0 | | | | | |"); continue
        B = [max(v["dis"], key=lambda e: P(e[4], e[5])) for v in N]; C = [c for v in N if len(v["dis"]) >= 5 and (c := spear([e[1] for e in v["dis"]], [P(e[4], e[5]) for e in v["dis"]])) is not None]; h_ = sum(min(b[4:6]) >= max(0.005, 1.5 * min(v["c"])) for b, v in zip(B, N)); n_ = len(R[p]["nodes"])
        if h_ >= 0.2 * n_ and n_ >= 5: hit.append(p)
        print(f"| {p} | {GROUP[p]} | {n_} | {st.median(v['nd'] for v in N):.0f} | {med([min(v['c']) for v in N])} / {med([min(v['g'][:2]) for v in N if v['g']])} / {med([min(b[4:6]) for b in B])} | {pc(h_, n_)} | {'—' if not C else f'{st.median(C):.2f}'} | {st.median(b[0] + 1 for b in B):.0f} | {st.median(v['it'][0] for v in N):.0f} / {st.median(v['it'][1] for v in N):.0f} / {st.median(st.mean(e[6] for e in v['dis']) for v in N):.0f} |")
    print("\n当たりの節が 2 割以上:", len(hit), hit)
if md == "mix":
    S = lambda e: P(e[1], e[2]); KS = ["列", "和の全部", "和の一部", "整数の和", "クリーク全体", "クリーク半分", "D", "R", "Rカット"]
    print("| 問題 | 群 | 節 | 一番の種類の割合 (" + "/".join(KS) + ") | 1 列の一番 ÷ 全種類の一番 (積の根、中央値) | 小さい側 1 列 → 全種類 (中央値 %) |\n|---|---|---|---|---|---|")
    for p in ALL:
        if p not in R: continue
        N = [v["mix"] for v in R[p]["nodes"] if v["mix"]]; N = [q for q in N if max(map(S, q)) > 2 * e0]
        if not N: print(f"| {p} | {GROUP[p]} | 伸びのある節なし | | | |"); continue
        B = [max(q, key=S) for q in N]; C = [max([e for e in q if e[0] == "列"] or [["", 0, 0]], key=S) for q in N]
        print(f"| {p} | {GROUP[p]} | {len(N)} | {'/'.join(pc(sum(b[0] == k for b in B), len(B)) for k in KS)} | {st.median(S(c) / S(b) for c, b in zip(C, B)):.2f} | {med([min(c[1:3]) for c in C])} → {med([min(b[1:3]) for b in B])} |")
    # R だけでどこまで取れるか
    TY = [("1 列+R", {"列", "R"}), ("+Rカット", {"列", "R", "Rカット"}), ("+和の全部・全体", {"列", "R", "Rカット", "和の全部", "整数の和", "クリーク全体"}), ("+一部・半分", {"列", "R", "Rカット", "和の全部", "整数の和", "クリーク全体", "和の一部", "クリーク半分"}), ("+D", None)]
    print("\n種類を足していったときの、当たりの節の割合 (最良の候補の小さい側が 1 列の最良の 1.5 倍以上かつ隙間の 0.5% 以上) / 積で 1 列に勝つ節の割合 / 小さい側の中央値 (%)\n| 問題 | 群 | 節 | 節ごとの R の数 (元の行・カット、中央値) | 1 列 | " + " | ".join(t for t, _ in TY) + " |\n|---|---|---|---|---|" + "---|" * len(TY)); hit = {t: [] for t, _ in TY}
    for p in ALL:
        if p not in R: continue
        N = R[p]["nodes"]; c_ = [max([e for e in v["mix"] if e[0] == "列"] or [["", 0, 0]], key=S) for v in N]; o = []
        for t, ks in TY:
            b_ = [max([e for e in v["mix"] if ks is None or e[0] in ks] or [["", 0, 0]], key=S) for v in N]; a = sum(min(b[1:3]) >= max(0.005, 1.5 * min(c[1:3])) for b, c in zip(b_, c_)) / len(N); w = sum(S(b) > 1.0001 * S(c) for b, c in zip(b_, c_)) / len(N)
            if a >= 0.2 and len(N) >= 5: hit[t].append(p)
            o.append(f"{100 * a:.0f} / {100 * w:.0f} / {med([min(b[1:3]) for b in b_])}")
        print(f"| {p} | {GROUP[p]} | {len(N)} | {st.median(v['nR'][0] for v in N):.0f}・{st.median(v['nR'][1] for v in N):.0f} | {med([min(c[1:3]) for c in c_])} | " + " | ".join(o) + " |")
    for t, h_ in hit.items(): print(f"\n{t}: 当たりの節が 2 割以上 {len(h_)} (対照でない {sum(GROUP[p] != '対照' for p in h_)}) {h_}")
    SC = {"分数": lambda e: e[4]["f"], "深さ": lambda e: e[4]["dep"], "罰金 (積)": lambda e: max(e[4]["pen"][0], 1e-9) * max(e[4]["pen"][1], 1e-9), "罰金 (小さい側)": lambda e: min(e[4]["pen"]), "伝播 (積)": lambda e: (1 + e[4]["pr"][0]) * (1 + e[4]["pr"][1]), "履歴": lambda e: P(*e[4]["hs"]) if e[4]["hs"] else -1}
    def rk(q, f): o = sorted(range(len(q)), key=lambda i: -f(q[i])); r = [0] * len(q); [r.__setitem__(i, k) for k, i in enumerate(o)]; return r
    SETS = {k: (k,) for k in SC} | {f"{a}+{b}": (a, b) for i, a in enumerate(SC) for b in list(SC)[i + 1:]} | {"深さ+罰金 (積)+履歴": ("深さ", "罰金 (積)", "履歴"), "分数+罰金 (積)+履歴": ("分数", "罰金 (積)", "履歴")}; K = [1, 2, 3, 5, 8, 10, 15, 20, 30, 40]
    def order(q, s): rs = [rk(q, SC[a]) for a in s]; return sorted(range(len(q)), key=lambda i: sum(r[i] for r in rs)) # 履歴は「ある」ものを先に
    def rate(ps, s, onlycol=False, ks=None): # ks: この種類の中だけで (一番もその中の一番)
        A = []
        for p in ps:
            a = [0] * len(K); n_ = 0
            for v in R[p]["nodes"]:
                q = v["mix"] if ks is None else [e for e in v["mix"] if e[0] in ks]; t = max(map(S, q), default=0)
                if t <= 2e-5: continue
                q2 = [e for e in q if e[0] == "列"] if onlycol else q; o = order(q2, s); n_ += 1
                for i, k in enumerate(K): a[i] += max((S(q2[j]) for j in o[:k]), default=0) >= 0.9 * t
            if n_ >= 3: A.append([x / n_ for x in a])
        return [st.mean(c) for c in zip(*A)], len(A)
    ps = [p for p in ALL if p in R]; od, ev = ps[::2], ps[1::2]
    print("\n点数の上位 k 本に、全種類の本当の一番の 9 割以上が入る節の割合 (問題ごとの平均、%)。選ぶ = 奇数番目、確かめる = 偶数番目の問題\n| 点数 | 組 | " + " | ".join(f"k={k}" for k in K) + " |\n|---|---|" + "---|" * len(K)); T = sorted(SETS, key=lambda s: -sum(rate(od, SETS[s])[0][:8] or [0]))
    for s in T[:12] + [s for s in SC if s not in T[:12]]:
        for nm, q in (("選ぶ", od), ("確かめる", ev)): a, n_ = rate(q, SETS[s]); print(f"| {s} | {nm} ({n_}) | " + " | ".join(f"{100 * v:.0f}" for v in a) + " |")
    for nm, q in (("選ぶ", od), ("確かめる", ev)): a, n_ = rate(q, SETS[T[0]], True); print(f"| 1 列だけを {T[0]} で | {nm} ({n_}) | " + " | ".join(f"{100 * v:.0f}" for v in a) + " |")
    it = {k: [e[3] for p in ps for v in R[p]["nodes"] for e in v["mix"] if e[0] == k] for k in KS}; print("\n両側の LP の反復数の中央値:", {k: st.median(v) for k, v in it.items() if v})
    print("\n同じ表を「1 列 + R + Rカット」の中だけで (BRROW 用)\n| 点数 | 組 | " + " | ".join(f"k={k}" for k in K) + " |\n|---|---|" + "---|" * len(K)); KR = {"列", "R", "Rカット"}
    for s in sorted(SETS, key=lambda s: -sum(rate(od, SETS[s], ks=KR)[0][:8] or [0]))[:8] + list(SC):
        for nm, q in (("選ぶ", od), ("確かめる", ev)): a, n_ = rate(q, SETS[s], ks=KR); print(f"| {s} | {nm} ({n_}) | " + " | ".join(f"{100 * v:.0f}" for v in a) + " |")
    print("\nR と Rカットの中だけで\n| 点数 | 組 | " + " | ".join(f"k={k}" for k in K) + " |\n|---|---|" + "---|" * len(K)); KR = {"R", "Rカット"}
    for s in sorted(SETS, key=lambda s: -sum(rate(ps, SETS[s], ks=KR)[0][:8] or [0]))[:6] + list(SC): a, n_ = rate(ps, SETS[s], ks=KR); print(f"| {s} | 全部 ({n_}) | " + " | ".join(f"{100 * v:.0f}" for v in a) + " |")
