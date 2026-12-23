"""tonight4 を種を増やしてまとめる (HEAD5 の依頼、2026-12-23、GU3W): python3 ana_seeds.py res_*.jsonl ../oneback_20261223/res_seeds_FVQq.jsonl
- 1T は種 1〜4、4T は種 1〜3。札は n4_{pre,post}・n4t4_{pre,post}。FVQq の sd_{pre,post} (1T、6 問) は n4 に読み替え、種 1〜4 だけを使う。
- 比は (秒 + 10) の相乗平均の post / pre。時間切れは上限 (300)。問題ごとに種の平均をとり、問題で引き直す bootstrap の 95% (1 万回、種 1)。
- 出す値: 種ごとの比、まとめの比と区間、同じ道筋 (状態・ノード数・目的値が同じ) の組を 1 と数えた比、解けた数、誤答 (目的値の食い違い)、
  揺れの大きい mc11・timtab1・noswot を除いた比。"""
import json, math, random, sys
SEEDS = {"n4": (1, 2, 3, 4), "n4t4": (1, 2, 3)}
EXCL = {"mc11", "timtab1", "noswot"}
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        th, arm = r["tag"].rsplit("_", 1)
        if th == "sd": th = "n4"
        if th not in SEEDS or r["seed"] not in SEEDS[th]: continue
        x = r["result"]; ok = x.get("status") == "optimal"
        R.setdefault(th, {}).setdefault(r["problem"], {}).setdefault(r["seed"], {})[arm] = (
            x.get("time") if ok else r["tl"], ok, x.get("nodes"), x.get("objective"))
def boot(v):
    random.seed(1); n = len(v); bs = sorted(math.exp(sum(random.choice(v) for _ in range(n)) / n) for _ in range(10000))
    return bs[250], bs[9749]
def lg(d): return math.log(d["post"][0] + 10) - math.log(d["pre"][0] + 10)
def gm(v): return math.exp(sum(v) / len(v))
for th in ("n4", "n4t4"):
    P = R.get(th, {})
    print(f"== {th} (種 {SEEDS[th]})")
    for s in SEEDS[th]:
        v = [lg(S[s]) for S in P.values() if s in S and len(S[s]) == 2]
        if v: lo, hi = boot(v); print(f"  種 {s}: {len(v)} 問 {gm(v):.3f} [{lo:.3f}, {hi:.3f}]")
    lr, lrs, lrx = [], [], []; sol = {"pre": 0, "post": 0}; npair = nsame = nbad = 0; miss = []
    for p, S in sorted(P.items()):
        ss = [s for s in SEEDS[th] if s in S and len(S[s]) == 2]
        if len(ss) < len(SEEDS[th]): miss.append(f"{p}({len(ss)})")
        if not ss: continue
        a = []; b = []
        for s in ss:
            d = S[s]; npair += 1; same = d["pre"][1:] == d["post"][1:]; nsame += same
            for k in sol: sol[k] += d[k][1]
            if d["pre"][1] and d["post"][1] and d["pre"][3] is not None and d["post"][3] is not None and \
               abs(d["pre"][3] - d["post"][3]) > 1e-6 * max(1.0, abs(d["pre"][3])): nbad += 1
            a.append(lg(d)); b.append(0.0 if same else lg(d))
        lr.append(sum(a) / len(a)); lrs.append(sum(b) / len(b))
        if p not in EXCL: lrx.append(lr[-1])
    print(f"  組 {npair} (問題 {len(lr)})、同じ道筋 {nsame}、解けた pre {sol['pre']} / post {sol['post']}、誤答 {nbad}")
    if miss: print("  種がそろわない問題:", " ".join(miss))
    for name, v in (("まとめ", lr), ("同じ道筋を 1", lrs), ("mc11・timtab1・noswot を除く", lrx)):
        if v: lo, hi = boot(v); print(f"  {name}: {len(v)} 問 {gm(v):.3f} [{lo:.3f}, {hi:.3f}]")
