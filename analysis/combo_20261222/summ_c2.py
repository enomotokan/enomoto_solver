"""c2 (P58 1T 種 2、5 腕) を問題ごとに並べる。基準は rk (ROWKEEP は既定に入ると決まった)。def は参考。
rkgr・all は GAP1=uwr 不採用で途中打ち切り (前半の一部だけ)。時間切れは tl で数える。ノード数も並べる。
引数: 結果ファイル (既定 res_c2*.jsonl)。種 3 の行があれば別に並べる。"""
import json, glob, math, sys
fs = sys.argv[1:] or sorted(glob.glob("res_c2*.jsonl"))
d = {}
for f in fs:
    for l in open(f):
        if l.strip():
            r = json.loads(l); d[(r["problem"], r["seed"], r["tag"][3:])] = r
ARMS = ["def", "rk", "rkfn", "rkgr", "all"]
T = lambda r: r["result"]["time"] if r["result"]["status"] == "optimal" else float(r["tl"])
keys = list(dict.fromkeys((p, s) for p, s, _ in d))
for seed in sorted({s for _, s in keys}):
    print(f"\n### 種 {seed}\n\n腕ごとの 秒 (ノード数)。* は時間切れ。比は rk に対する時間の比。\n")
    print("| 問題 | " + " | ".join(ARMS) + " | def/rk | rkfn/rk | rkgr/rk | all/rk | load |")
    print("|---" * (len(ARMS) + 6) + "|")
    lg = {a: [] for a in ARMS}; solved = {a: 0 for a in ARMS}; cnt = {a: 0 for a in ARMS}
    for p, s in keys:
        if s != seed: continue
        cell = []; rat = []
        rk = d.get((p, s, "rk"))
        for a in ARMS:
            r = d.get((p, s, a))
            if r is None: cell.append("-"); continue
            cnt[a] += 1; solved[a] += r["result"]["status"] == "optimal"
            cell.append(f"{T(r):.1f}{'' if r['result']['status']=='optimal' else '*'} ({r['result'].get('nodes')})")
        for a in ["def", "rkfn", "rkgr", "all"]:
            r = d.get((p, s, a))
            if r is None or rk is None: rat.append("-"); continue
            x = (T(r) + 10) / (T(rk) + 10); lg[a].append(math.log(x)); rat.append(f"{x:.2f}")
        ld = max((d[(p, s, a)].get("load", [0])[0] for a in ARMS if (p, s, a) in d), default=0)
        print(f"| {p} | " + " | ".join(cell) + " | " + " | ".join(rat) + f" | {ld:.1f} |")
    print("\n解けた数 (行のある数): " + ", ".join(f"{a} {solved[a]}/{cnt[a]}" for a in ARMS))
    print("rk に対するずらし幾何平均 (10 秒、両方に行のある問題): " + ", ".join(f"{a} {math.exp(sum(v)/len(v)):.3f} ({len(v)} 問)" for a, v in lg.items() if v))
