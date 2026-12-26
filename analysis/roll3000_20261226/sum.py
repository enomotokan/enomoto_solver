"""腕ごとの集計: python sum.py <ファイル> [基準の腕=def]。手間 (ticks) とノード数の比 (腕 / 基準、種ごとの対数の平均と t の 95% 区間)、道筋の同じ種の数"""
import json, math, os, sys
W = os.path.dirname(os.path.abspath(__file__)); base = sys.argv[2] if len(sys.argv) > 2 else "def"
T = {3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262, 11: 2.228, 12: 2.201, 13: 2.179, 14: 2.16, 15: 2.145, 16: 2.131}
D = {(j["name"], j["arm"], j["seed"]): j for j in map(json.loads, open(f"{W}/{sys.argv[1]}"))}
def ci(l):
    n = len(l); m = sum(l) / n; s = math.sqrt(sum((x - m) ** 2 for x in l) / max(1, n - 1)); t = T.get(n, 2.0) * s / math.sqrt(n)
    return f"{math.exp(m):.3f} [{math.exp(m - t):.3f}, {math.exp(m + t):.3f}]"
for n in dict.fromkeys(k[0] for k in D):
    arms = list(dict.fromkeys(k[1] for k in D if k[0] == n)); S = sorted({k[2] for k in D if k[0] == n}, key=int); print("##", n, "解けない・値違い:", [(k[1:], j["status"], j["obj"]) for k, j in D.items() if k[0] == n and (j["status"] != "optimal" or abs(j["obj"] - D[n, base, k[2]]["obj"]) > 1e-3)])
    print("種", *S)
    for a in arms:
        P = [(D[n, base, s], D[n, a, s]) for s in S if (n, a, s) in D and (n, base, s) in D]
        print(f"{a:12} n={len(P)} 手間 {ci([math.log(y['ticks'] / x['ticks']) for x, y in P])} ノード {ci([math.log((y['nodes'] + 1) / (x['nodes'] + 1)) for x, y in P])} 同じ {sum(x['nodes'] == y['nodes'] for x, y in P)} 遅い {sum(y['ticks'] > 1.001 * x['ticks'] for x, y in P)} |", *[f"{D[n, a, s]['nodes']}/{D[n, a, s]['ticks'] / 1e9:.0f}" if (n, a, s) in D else "-" for s in S])
