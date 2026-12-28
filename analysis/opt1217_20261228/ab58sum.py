"""python3 ab58sum.py <ab58.jsonl> [当てはまる数の分母 (P58 の 174 = 58 × 3)]: 組ごとの表と、問題 × スレッドの比 (秒に 0.1 を足した幾何平均)、
薄めた比 (札が働かない問題は比 1 とする)。両方時間切れの組は秒の比から除き、下界と解を出す"""
import json, math, sys, collections
R = {tuple(json.loads(l)["key"]): json.loads(l) for l in open(sys.argv[1])}; N = int(sys.argv[2]) if len(sys.argv) > 2 else 174
G = collections.defaultdict(list); tl = []; S = collections.defaultdict(lambda: [0, 0]); bad = 0
for (p, s, t, a), r in R.items():
    if a != "on" or (p, s, t, "def") not in R: continue
    d = R[p, s, t, "def"]; ok = [x["status"] == "optimal" for x in (d, r)]; S[t][0] += ok[0]; S[t][1] += ok[1]
    if all(ok): bad += abs(r["obj"] - d["obj"]) > 1e-6 * max(1, abs(d["obj"]))
    if not any(ok): tl.append((p, t, d, r)); continue
    G[t, p.split("__")[0]].append((p, math.log((r["time"] + .1) / (d["time"] + .1)), d, r))
A = collections.defaultdict(float)
for (t, b), v in sorted(G.items()):
    m = sum(x[1] for x in v) / len(v); A[t] += sum(x[1] for x in v)
    print(f"{t}T {b}: 比 {math.exp(m):.3f} | " + " / ".join(f"{d['time']:.1f}→{r['time']:.1f}秒 ({d['nodes']}→{r['nodes']})" for _, _, d, r in v))
for t in sorted(A): print(f"{t}T: 当てはまる {sum(len(v) for k, v in G.items() if k[0]==t)} 組の比 {math.exp(A[t]/sum(len(v) for k, v in G.items() if k[0]==t)):.3f}、薄めた比 (÷{N}) {math.exp(A[t]/N):.4f}、解けた {S[t][0]}→{S[t][1]}")
for p, t, d, r in tl: print(f"時間切れ {t}T {p}: 解 {d['obj']}→{r['obj']}、下界 {d['bound']}→{r['bound']}、ノード {d['nodes']}→{r['nodes']}")
print("値の食い違い", bad)
