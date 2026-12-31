"""B の集計: python3 bsum.py 出力.jsonl。局所最適の点 = b が種 3 つとも良い解を出さない点。抜けた = 新しい腕が 2 つ以上の種で良い解"""
import json, sys, os, collections
D = os.path.dirname(os.path.abspath(__file__)); K = json.load(open(D + "/pick.json")); chk = set(K["chk_tour"] + K["chk_clq"])
G = collections.defaultdict(lambda: collections.defaultdict(list)); P = {}; E = {}
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r["kind"] == "run": G[r["p"], r["pt"]][r["arm"]].append(r)
    elif r["kind"] == "prob": P[r["p"]] = r
    else: E[r["p"]] = r
T = collections.defaultdict(lambda: [0, 0, 0, 0, 0.0, 0.0]); esc = collections.defaultdict(set); stuck = 0; stp = set()
print("| 問題 | 点 | 出発の値 | b 良い数・最良 | k | r | t |\n|---|---|---|---|---|---|---|")
for (p, pt), A in sorted(G.items()):
    if any(len(v) < 3 for v in A.values()): print("途中:", p, pt); continue
    n = {a: sum(r["obj"] is not None for r in v) for a, v in A.items()}; bst = {a: min((r["obj"] for r in v if r["obj"] is not None), default=None) for a, v in A.items()}
    z = A["b"][0]["z0"]; st = n["b"] == 0; stuck += st; stp |= {p} if st else set()
    for a, v in A.items():
        t = T[a]; t[0] += 3; t[1] += n[a]; t[2] += st; t[3] += st and n[a] >= 2
        if z is not None:
            t[4] += sum((z - r["obj"]) / max(abs(z), 1e-9) for r in v if r["obj"] is not None); t[5] += sum(r["work"] for r in v)
        if st and n[a] >= 2: esc[a].add((p, pt))
    f = lambda a: "-" if a not in n else f"{n[a]}/3 {'' if bst[a] is None else '%.6g' % bst[a]}" + (" **抜けた**" if st and n[a] >= 2 else "")
    print(f"| {p}{' (確)' if p in chk else ''} | {pt}{' 局所' if st else ''} | {'なし' if z is None else '%.6g' % z} | {f('b')} | {f('k')} | {f('r')} | {f('t')} |")
print(f"\n局所最適の点 {stuck} (問題 {len(stp)})\n| 腕 | 良い解の割合 | 局所最適から抜けた | 抜けた問題 (うち確かめ用) | 良くなった割合の和 / 1e9 非零 |\n|---|---|---|---|---|")
for a, t in T.items():
    q = {p for p, _ in esc[a]}; print(f"| {a} | {t[1]}/{t[0]} | {t[3]}/{t[2]} | {len(q)} ({len(q & chk)}): {' '.join(sorted(q))} | {t[4] / max(t[5], 1) * 1e9:.4f} |")
no = [p for p in K["sel"] + sorted(chk) if not any(k[0] == p for k in G)]; print("\n点がない:", *no)
S = collections.defaultdict(lambda: [0, 0])
for (p, pt), A in G.items():
    for a, v in A.items():
        for r in v: S[a][0] += r["secs"]; S[a][1] += r["work"]
print("秒 / 1e8 非零:", {a: round(s / w * 1e8, 2) for a, (s, w) in S.items()})
