"""P58 1T の秒の比べ (z0 = MEMLP の直し 7 件を戻した版、z1 = 入れた版): 問題ごとの道筋の一致と秒の比の相乗平均。
python3 analysis/memlp_20261224/p58_ana.py [res_p58.jsonl]"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; L = D.parent / "dynparam_20261223/logs"
R = {(r["problem"], r["tag"]): r["result"] for r in map(json.loads, open(D / (sys.argv[1] if len(sys.argv) > 1 else "res_p58.jsonl")))}
def tick(p, t):
    lg = gzip.open(L / f"{t}_{p}_s1_ours.log.gz", "rt", errors="replace").read()
    m = re.findall(r"^TICKSUM .*", lg, re.M)
    return m[-1] if m else ""
G = []; T = []; nd = 0
for p in dict.fromkeys(k[0] for k in R):
    ks = [k for k in range(1, 6) if (p, f"z0_{k}") in R and (p, f"z1_{k}") in R]
    if not ks: continue
    a = [R[p, f"z0_{k}"] for k in ks]; b = [R[p, f"z1_{k}"] for k in ks]
    ta, tb = tick(p, "z0_1"), tick(p, "z1_1")
    key = lambda r: (r["status"], r["objective"], r["nodes"])
    if any(r["status"] == "time_limit" for r in a + b):
        g = lambda s: float(re.search(r"total=(\S+)", s)[1])
        T.append(p); print(f"{p:20s} 時間切れ ノード {a[0]['nodes']} → {b[0]['nodes']} 手間の比 {g(tb) / g(ta):.3f} 状態 {a[0]['status']} {b[0]['status']} 目的値 {a[0]['objective']} {b[0]['objective']}"); continue
    same = len({key(r) for r in a + b}) == 1 and ta == tb and ta != ""
    nd += not same
    v = [y["time"] / x["time"] for x, y in zip(a, b)]; g = math.exp(sum(map(math.log, v)) / len(v)); m = sum(r["time"] for r in a) / len(a)
    G.append((p, m, g, m * g)); print(f"{p:20s} {m:8.2f} 秒 比 {g:.3f} [{min(v):.3f}-{max(v):.3f}] n={len(v)} 道筋 {'同じ' if same else '違う'}")
gm = lambda q: math.exp(sum(math.log(x[2]) for x in q) / len(q)) if q else float("nan")
print(f"解けた {len(G)} 問 道筋の違い {nd} 相乗平均 {gm(G):.3f} / 1 秒以上 {sum(x[1] >= 1 for x in G)} 問 {gm([x for x in G if x[1] >= 1]):.3f} / 秒の和の比 {sum(x[3] for x in G) / sum(x[1] for x in G):.3f} / 時間切れ {len(T)} 問")
