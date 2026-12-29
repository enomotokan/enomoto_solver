"""nodebal.jsonl の表"""
import json, sys, collections, statistics as st
D = collections.defaultdict(list)
for q in map(json.loads, open(sys.argv[1])): D[q["p"], "1-2" if q["dep"] < 3 else "3-5" if q["dep"] < 6 else "6-10"].append(q)
print("| 問題 | 深さ | ノード | 大域の破れが残る | 本数・破れの中央 | ノードの残りの差を閉じた割合の平均 (刈れた数) | 枝だけの式がさらに破れる | 本数・破れの中央 | さらに閉じた割合の平均 (刈れた数) |\n|---|---|---|---|---|---|---|---|---|")
for (p, d), L in sorted(D.items()):
    A = [q for q in L if q["g"][0]]; M = [q for q in L if q["zg"] is not None]; B = [q for q in M if q["l"][0]]; f = lambda a, b, q: 1.0 if b is None else max(0, min(b, q["opt"]) - min(a, q["opt"])) / (q["opt"] - q["z"]); K = lambda z, q: z is None or z >= q["opt"] - 1e-6
    md = lambda T, k: f'{st.median(q[k][0] for q in T):g}・{st.median(q[k][1] for q in T):.3f}' if T else "—"
    print(f'| {p} | {d} | {len(L)} | {len(A)} ({len(A)/len(L):.0%}) | {md(A,"g")} | {sum(f(q["z"],q["zg"],q) for q in L)/len(L):.1%} ({sum(K(q["zg"],q) for q in L)}) | {len(B)} ({len(B)/max(1,len(M)):.0%}) | {md(B,"l")} | {sum(f(q["zg"],q["zl"],q) for q in M)/max(1,len(M)):.1%} ({sum(K(q["zl"],q) and not K(q["zg"],q) for q in M)}) |')
