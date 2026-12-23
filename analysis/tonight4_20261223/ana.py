"""今日の既定 4 つの前後比べの集計: python3 ana.py res_*.jsonl
- 札 n4_{pre,post} (1T)・n4t4_{pre,post} (4T) (today4 の ana.py の写し)。秒は時間切れなら上限 (300)。比は (秒 + 10) の相乗平均の post / pre。
- 「道筋が同じ」= 同じ (問題, 種) で pre と post の状態・ノード数・目的値が同じ。その組の比を 1 にした見方も出す (1T の時間の揺れを除く)。
- 区間は問題で引き直す bootstrap の 95% (1 万回、種 1)。
- 解けた数、1T と 4T で向きが逆の問題 (問題ごとの比が一方で < 0.9、他方で > 1.1)。"""
import json, math, random, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        th, arm = r["tag"].rsplit("_", 1)
        x = r["result"]; ok = x.get("status") == "optimal"
        R.setdefault(th, {}).setdefault(r["problem"], {}).setdefault(r["seed"], {})[arm] = (
            x.get("time") if ok else r["tl"], ok, x.get("nodes"), x.get("objective"))
def boot(v):
    random.seed(1); n = len(v); bs = sorted(math.exp(sum(random.choice(v) for _ in range(n)) / n) for _ in range(10000))
    return bs[250], bs[9749]
per = {}
for th, P in sorted(R.items()):
    lr, lr_same, moved = [], [], []
    sol = {"pre": 0, "post": 0}; n_same = 0; n_pair = 0
    per[th] = {}
    for p, S in P.items():
        ss = [s for s in S if "pre" in S[s] and "post" in S[s]]
        if not ss: continue
        a = [math.log(S[s]["post"][0] + 10) - math.log(S[s]["pre"][0] + 10) for s in ss]
        b = []
        for s in ss:
            n_pair += 1
            for k in sol: sol[k] += S[s][k][1]
            same = S[s]["pre"][1:] == S[s]["post"][1:]
            n_same += same
            b.append(0.0 if same else math.log(S[s]["post"][0] + 10) - math.log(S[s]["pre"][0] + 10))
        lr.append(sum(a) / len(a)); lr_same.append(sum(b) / len(b)); per[th][p] = math.exp(lr[-1])
        if any(x != 0.0 for x in b): moved.append(lr_same[-1])
    print(f"== {th}: 組 {n_pair} (問題 {len(lr)})、道筋が同じ組 {n_same}、解けた pre {sol['pre']} / post {sol['post']}")
    lo, hi = boot(lr); print(f"  58 問 (そのまま): {math.exp(sum(lr)/len(lr)):.3f} [{lo:.3f}, {hi:.3f}]")
    lo, hi = boot(lr_same); print(f"  58 問 (道筋が同じ組を 1): {math.exp(sum(lr_same)/len(lr_same)):.3f} [{lo:.3f}, {hi:.3f}]")
    if moved:
        lo, hi = boot(moved); print(f"  動いた問題 {len(moved)} 問: {math.exp(sum(moved)/len(moved)):.3f} [{lo:.3f}, {hi:.3f}]")
    big = sorted(per[th].items(), key=lambda kv: kv[1])
    print("  比の小さい 5 問:", ", ".join(f"{p} {v:.2f}" for p, v in big[:5]))
    print("  比の大きい 5 問:", ", ".join(f"{p} {v:.2f}" for p, v in big[-5:]))
ths = sorted(per)
if len(ths) == 2:
    a, b = per[ths[0]], per[ths[1]]
    opp = [p for p in a if p in b and ((a[p] < 0.9 and b[p] > 1.1) or (a[p] > 1.1 and b[p] < 0.9))]
    print(f"1T と 4T で向きが逆 ({ths[0]} / {ths[1]}): " + (", ".join(f"{p} {a[p]:.2f}/{b[p]:.2f}" for p in opp) or "なし"))
