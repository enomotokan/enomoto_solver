"""F・F3・G の集計: python3 fsum.py fj 出力.jsonl ... / python3 fsum.py grp g.jsonl"""
import json, sys, os, collections, statistics as S
D = os.path.dirname(os.path.abspath(__file__)); K = json.load(open(D + "/pick.json")); chk = set(K["chk_tour"] + K["chk_clq"]); md = lambda v: S.median(v) if v else None
R = [json.loads(l) for f in sys.argv[2:] for l in open(f)]; nm = lambda p: p + (" (確)" if p in chk else ""); f = lambda v: "-" if v is None else f"{v:.6g}"
if sys.argv[1] == "fj":
    F, M = (collections.defaultdict(lambda: collections.defaultdict(dict)) for _ in "ab")
    for r in R:
        if r["kind"] in ("fj", "mix"): (F if r["kind"] == "fj" else M)[r["p"]][r["arm"]][r["seed"]] = r
    arms = sorted({a for v in F.values() for a in v} - {"f0"}); W = {a: [[], [], [], []] for a in arms}
    print("### FJ だけ (同じ手間、種 5)。解の出た種の数・違反行の最少の中央値・1 手の手間の倍率\n| 問題 | f0 | " + " | ".join(arms) + " |\n|" + "---|" * (len(arms) + 2))
    for p in sorted(F):
        A = F[p]; q = lambda a: sum(r["first"] is not None for r in A[a].values()); l = lambda a: md([r["least"] for r in A[a].values()]); per = lambda a: md([(r["jump"] + r["chain"]) / max(r["steps"], 1) for r in A[a].values()]); row = [f"{q('f0')} / {f(l('f0'))}"]
        for a in arms:
            if len(A.get(a, {})) < 5: row.append("-"); continue
            d = q(a) - q("f0"); W[a][0 if d >= 2 else 1 if d <= -2 else 2].append(p); e = "" if a == "f0" else f" / x{per(a) / max(per('f0'), 1e-9):.2g}"
            if q(a) == q("f0") == 0 or True: W[a][3].append((l(a), l("f0"), q(a), q("f0")))
            row.append(f"{q(a)} / {f(l(a))}{e}" + (" **+**" if d >= 2 else " **−**" if d <= -2 else ""))
        print(f"| {nm(p)} | " + " | ".join(row) + " |")
    for a in arms:
        z = [t for t in W[a][3] if t[2] == t[3] == 0]; tr = [r for p in F for r in F[p].get(a, {}).values()]
        print(f"\n{a}: 解の種が 2 つ以上多い {len(W[a][0])} {W[a][0]}・少ない {len(W[a][1])} {W[a][1]}。両方解なしの {len(z)} 問で違反の最少が減った {sum(x < y for x, y, *_ in z)}・増えた {sum(x > y for x, y, *_ in z)}")
        pr = [sum(r["pair"][k] for r in tr) for k in range(4)]; st = sum(r["steps"] for r in tr); ch = sum(r["chain"] for r in tr)
        if pr[0]: 
            v = [sum(r["pair"][1] for r in F[p][a].values()) / max(1, sum(r["pair"][0] for r in F[p][a].values())) for p in F if a in F[p] and sum(r["pair"][3] for r in F[p][a].values())]
            print(f"  和の最良が直した後も最良: 合計 {pr[1] / pr[0]:.1%}、問題ごとの中央値 {md(v):.1%}・最低 {min(v):.1%} (付け替えの起きた {len(v)} 問)。見送り {pr[2]}、付け替え ÷ 手 {pr[3] / st:.1%}")
        if ch: print(f"  連鎖: 当たり {sum(r['ok'] for r in tr)}/{sum(r['tries'] for r in tr)}、手間の割合 {ch / sum(r['jump'] + r['chain'] for r in tr):.0%}")
    print("\n### 混ぜた形 (5 秒、種 3)。最初の解の秒の中央値・終わりの値の中央値\n| 問題 | f0 | " + " | ".join(arms) + " |\n|" + "---|" * (len(arms) + 2)); G = {a: [[], []] for a in arms}
    for p in sorted(M):
        A = M[p]; inf = float("inf"); o = lambda a, s, k: inf if A[a][s][k] is None else A[a][s][k]; t = lambda a: f"{f(md([r['first'] for r in A[a].values() if r['first'] is not None]))}・{f(md([r['obj'] for r in A[a].values() if r['obj'] is not None]))} ({sum(r['obj'] is not None for r in A[a].values())}/3)"; row = [t("f0")]
        for a in arms:
            if len(A.get(a, {})) < 3 or len(A["f0"]) < 3: row.append("-"); continue
            E = lambda x, y: x < y - 1e-6 * max(1, abs(y)) if y < inf else x < inf
            w = sum(E(o(a, s, "obj"), o("f0", s, "obj")) for s in A[a]); l = sum(E(o("f0", s, "obj"), o(a, s, "obj")) for s in A[a]); m = ""
            if w >= 2: G[a][0].append(p); m = " **+**"
            if l >= 2: G[a][1].append(p); m = " **−**"
            row.append(t(a) + m)
        print(f"| {nm(p)} | " + " | ".join(row) + " |")
    for a in arms: print(f"\n{a} 混ぜた形: 種 2 つ以上で終わりの値が良い {len(G[a][0])} {G[a][0]}・悪い {len(G[a][1])} {G[a][1]}")
else:
    A = collections.defaultdict(lambda: collections.defaultdict(list)); P = {}
    for r in R:
        if r["kind"] == "grp": A[r["p"]][r["arm"], r["pt"]].append(r)
        if r["kind"] == "grpprob": P[r["p"]] = r
    print("| 問題 | 組の列 / 0-1 列 | 組の行を破る・直す動き (b) | 最初の解 (種 3) b・gl・gr | 値の勝ち負けの点 gl | gr |\n|---|---|---|---|---|---|"); T = {"gl": {}, "gr": {}}; inf = float("inf")
    for p in sorted(A):
        g = P[p]; b = [r["stat"] for (a, _), v in A[p].items() if a == "b" for r in v]; n = max(1, sum(s[0] for s in b)); fs = lambda a: sum(r["obj"] is not None for r in A[p].get((a, "start"), [])); c = {}
        for a in T:
            w = l = 0
            for (x, pt), v in A[p].items():
                if x != "b" or len(v) < 3 or len(A[p].get((a, pt), [])) < 3: continue
                m = lambda v: S.median([inf if r["obj"] is None else r["obj"] for r in v]); u, y = m(A[p][a, pt]), m(v)
                if u == y == inf: continue
                e = 1e-6 * max(1, abs(y)) if y < inf else 0; w += u < y - e; l += u > y + e
            c[a] = (w, l); d = fs(a) - fs("b"); T[a][p] = 1 if (w > l and d >= 0) or d >= 2 else -1 if (l > w and d <= 0) or d <= -2 else 0
        if g["groups"]: print(f"| {nm(p)} | {g['cols']} / {g['bins']} | {sum(s[1] for s in b) / n:.0%}・{sum(s[2] for s in b) / n:.0%} | {fs('b')}・{fs('gl')}・{fs('gr')} | {c['gl'][0]} 勝 {c['gl'][1]} 負 | {c['gr'][0]} 勝 {c['gr'][1]} 負 |")
    Q = [p for p in A if P[p]["groups"]]
    for z, t in ((1, "両方勝ち"), (-1, "両方負け")): X = [p for p in Q if T["gl"][p] == T["gr"][p] == z]; print(f"\n{t}: {len(X)} {X}")
    print(f"\n割れた・引き分け: {len([p for p in Q if T['gl'][p] != T['gr'][p] or T['gl'][p] == 0])}、組のない問題: {[p for p in A if not P[p]['groups']]}")
