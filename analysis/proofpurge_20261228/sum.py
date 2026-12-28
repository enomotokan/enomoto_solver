"""python3 sum.py <jsonl>...: 問題ごとに 秒・ノードの速さの比 (両方とも時間切れなら同じ秒で進んだノード数の比、直し + PURGE ÷ 元)、道筋の一致"""
import json, math, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f): x = json.loads(l); R[tuple(x["key"])] = x
G = {}
for (p, s, t, a) in R:
    if a == "base" and (p, s, t, "purge") in R: G.setdefault((t, p), []).append((s, R[p, s, t, "base"], R[p, s, t, "purge"]))
for (t, p), L in sorted(G.items()):
    q, S = [], []
    for s, b, u in sorted(L, key=lambda z: z[0]):
        q.append(math.log(u["time"] / b["time"]) - (math.log(max(u["nodes"], 1) / max(b["nodes"], 1)) if "limit" in b["status"] and "limit" in u["status"] else 0))
        same = all(b[k] == u[k] for k in ("nodes", "objective", "lp_iterations", "ticks"))
        S.append(f"s{s} {b['time']:.1f}→{u['time']:.1f}秒 ノード {b['nodes']}→{u['nodes']}{' 同' if same else ''} {b['status'][:4]}/{u['status'][:4]} 解 {b['objective']}/{u['objective']}")
    print(f"{t}T {p}: 比 {math.exp(sum(q)/len(q)):.3f} | " + " | ".join(S))
