"""python3 ksum.py s s.jsonl [出す問題の下限の本数] / python3 ksum.py E e.jsonl"""
import json, sys, os, collections, statistics as S
R = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../.."); O = {}; K = json.load(open(R + "/analysis/chaincnt_20261231/pick.json")); sel = set(K["sel"])
for l in open(R + "/scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) == 3 and t[0] in ("=opt=", "=best="): O[t[1]] = float(t[2])
D = [json.loads(l) for l in open(sys.argv[2])]; E = {r["p"]: r for r in D if r["kind"] == "end"}
if sys.argv[1] == "s":
    Q = {r["p"]: r for r in D if r["kind"] == "kern"}; H = [r for r in Q.values() if r["rows"]]; md = lambda v: S.median(v) if v else None; rt = lambda k, x: [r[k][x] / r[k]["k"] for r in H if r[k]["k"]]
    print(f"前処理の後まで行った {len(Q)}/{len(E)} 問 (残り: {[p for p in E if p not in Q]})\n整数列だけの等式がある {len(H)} 問、うち整数列だけの問題 {sum(r['nint'] == r['n'] for r in H)}、使えるベクトルがある {sum(r['uniq'] > 0 for r in H)}、諦めた成分がある {sum(r['gave'] > 0 for r in H)}")
    for k in ("raw", "H", "L"): V = [r[k] for r in H if r[k]["k"]]; print(f"{k}: 問題 {len(V)}、1 本の非零 (問題ごとの中央値の) 中央値 {md([v['nz50'] for v in V])}・上位 1/4 {sorted(v['nz50'] for v in V)[3 * len(V) // 4]}、係数の最大 中央値 {md([v['mx50'] for v in V])}、非零 20 以下かつ係数 10 以下が中央値の問題 {sum(v['nz50'] <= 20 and v['mx50'] <= 10 for v in V)}")
    for k in ("H", "L"): print(f"{k}: c d ≠ 0 の割合 中央値 {md(rt(k, 'cd')):.0%}、「ちょうど 1 つ」の行だけに触れる割合: 全部 {sum(x == 1 for x in rt(k, 'one'))} 問・半分以上 {sum(x >= .5 for x in rt(k, 'one'))} 問・0 {sum(x == 0 for x in rt(k, 'one'))} 問")
    print("作る秒 (合計) 中央値", md([sum(r["secs"]) for r in H]), "1 秒を越える", sum(sum(r["secs"]) > 1 for r in H)); print("ベクトルのある問題:", *sorted(p for p, r in Q.items() if r["uniq"]))
else:
    G = collections.defaultdict(lambda: collections.defaultdict(dict)); X = {r["p"]: r for r in D if r["kind"] == "direct"}; T = collections.defaultdict(lambda: [[], []])
    for r in D:
        if r["kind"] == "end300": G[r["p"]][r["arm"]][r["seed"]] = r
    v = lambda r: r["z0"] if r["obj"] is None else r["obj"]; lt = lambda a, b: a < b - 1e-6 * max(1, abs(b))
    print("| 問題 | 終わりの解 (最良値) | b 良い数・最良 | b2 | k | v | 1 本足すだけで良くなる d |\n|---|---|---|---|---|---|---|")
    for p, A in sorted(G.items()):
        z = X[p]["z0"]; row = []
        if p in O and abs(z - O[p]) <= 1e-4 * max(1, abs(O[p])): continue
        n = {a: sum(r["obj"] is not None for r in A[a].values()) for a in A}
        for a in ("b", "b2", "k", "v"):
            if a not in A: row.append("-"); continue
            w = sum(lt(v(A[a][s]), v(A["b"][s])) for s in A[a] if s in A["b"]); l = sum(lt(v(A["b"][s]), v(A[a][s])) for s in A[a] if s in A["b"]); m = ""
            if a != "b" and (n[a] - n["b"] >= 2 or w >= 4) and not (n["b"] - n[a] >= 2 or l >= 4): T[a][0].append(p); m = " **勝**"
            if a != "b" and (n["b"] - n[a] >= 2 or l >= 4) and not (n[a] - n["b"] >= 2 or w >= 4): T[a][1].append(p); m = " **負**"
            row.append(f"{n[a]}/{len(A[a])}" + (f" {min(v(r) for r in A[a].values()):.6g}" if n[a] else "") + m)
        c = "" if E[p]["inc"] is None or abs(E[p]["inc"] - z) <= 1e-5 * max(1, abs(z)) else f" (出力の最後 {E[p]['inc']:.6g} と違う)"
        print(f"| {p}{'' if p in sel else ' (確)'} | {z:.6g} ({O.get(p, float('nan')):.6g}){c} | " + " | ".join(row) + f" | {X[p]['good']} |")
    print("\n数えなかった:", {p: r["err"][-60:] or "最適に届いた・時間切れでない" for p, r in E.items() if p not in G})
    for a in ("b2", "k", "v"): W, L = T[a]; print(f"{a}: 勝ち {len(W)} (うち選んでいない {len([p for p in W if p not in sel])}) {W}・負け {len(L)} {L}")
