"""一つずつ戻す比べの集計 (tonight4 の ana.py の写し。pre = 1 つだけ戻した形): python3 ana.py res_*.jsonl
- 札 ob{p,h,w,b}_{pre,post} (1T)。秒は時間切れなら上限 (300)。比は (秒 + 10) の相乗平均の post / pre。
- 「道筋が同じ」= 同じ (問題, 種) で pre と post の状態・ノード数・目的値が同じ。その組の比を 1 にした見方も出す (1T の時間の揺れを除く)。
- 区間は問題で引き直す bootstrap の 95% (1 万回、種 1)。
- 解けた数。最後に問題ごとの比を表ごとに並べる (4 つを全部戻した tonight4 の n4 の比を ../tonight4_20261223 から読んで添える)。"""
import json, math, random, sys
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        th, arm = r["tag"].rsplit("_", 1)
        if r.get("threads", 1) != 1: th += f"t{r['threads']}"  # 4T の結果は札が同じなので threads で分ける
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
    lo, hi = boot(lr); print(f"  全問 (そのまま): {math.exp(sum(lr)/len(lr)):.3f} [{lo:.3f}, {hi:.3f}]")
    lo, hi = boot(lr_same); print(f"  全問 (道筋が同じ組を 1): {math.exp(sum(lr_same)/len(lr_same)):.3f} [{lo:.3f}, {hi:.3f}]")
    if moved:
        lo, hi = boot(moved); print(f"  動いた問題 {len(moved)} 問: {math.exp(sum(moved)/len(moved)):.3f} [{lo:.3f}, {hi:.3f}]")
    big = sorted(per[th].items(), key=lambda kv: kv[1])
    print("  比の小さい 5 問:", ", ".join(f"{p} {v:.2f}" for p, v in big[:5]))
    print("  比の大きい 5 問:", ", ".join(f"{p} {v:.2f}" for p, v in big[-5:]))
import glob, os
R0 = {}
for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../tonight4_20261223/res_t1_*.jsonl")):
    for l in open(f):
        r = json.loads(l); x = r["result"]; ok = x.get("status") == "optimal"
        R0.setdefault(r["problem"], {}).setdefault(r["seed"], {})[r["tag"].rsplit("_", 1)[1]] = x.get("time") if ok else r["tl"]
def r0(p):
    v = [math.log(d["post"] + 10) - math.log(d["pre"] + 10) for d in R0.get(p, {}).values() if len(d) == 2]
    return math.exp(sum(v) / len(v)) if v else float("nan")
ths = sorted(per); ps = sorted(set().union(*[per[t] for t in ths]), key=lambda p: -r0(p))
print("問題ごとの比 post / 戻し (n4 = 4 つ全部、tonight4):")
print("  " + "問題".ljust(22) + "n4".rjust(7) + "".join(t.rjust(7) for t in ths))
for p in ps:
    print("  " + p.ljust(22) + f"{r0(p):7.2f}" + "".join((f"{per[t][p]:7.2f}" if p in per[t] else "      -") for t in ths))
