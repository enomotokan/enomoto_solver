# D2B_AGE の天井の集計 (HEAD5 の依頼、JCST): python3 summ_d2b.py [res_d2b_t1_JCST.jsonl]
# 比は (t+10) の幾何平均で、腕 ÷ 既定 (a5)。区間は問題・種の組の log 比の t 区間 (95%)。
# 「同じ道筋」は状態とノード数が既定と同じ組 (その組の比を 1 と数える)。良い値は、問題・種ごとに (t+10) が一番小さい腕 (5% 以内は同点)。
import json, math, sys, os
from collections import defaultdict
D = os.path.dirname(os.path.abspath(__file__))
# 引数: 結果ファイル (いくつでも、既定は d2bage の res_d2b_*.jsonl 全部) と `--ex 問題,問題` (除く問題)
import glob
args = sys.argv[1:]; EX = set()
if "--ex" in args:
    i = args.index("--ex"); EX = set(args[i + 1].split(",")); del args[i:i + 2]
fns = args or sorted(glob.glob(os.path.join(D, "res_d2b_*.jsonl")))
R = {}
for fn in fns:
    for l in open(fn):
        r = json.loads(l)
        if r["problem"] not in EX: R[(r["tag"].split("_")[1], r["problem"], r["seed"])] = r["result"]
if EX: print("除いた問題:", ",".join(sorted(EX)))
arms = ["a2", "a10", "ainf"]; ALL = ["a2", "a5", "a10", "ainf"]
probs = sorted({p for _, p, _ in R}); seeds = sorted({s for _, _, s in R})
t = lambda x: x["time"] + 10
def ci(v):
    n = len(v); m = sum(v) / n
    if n < 2: return m, float("nan"), float("nan")
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)); q = 2.0 if n > 30 else {2: 12.7, 3: 4.30, 4: 3.18, 5: 2.78}.get(n, 2.1)
    return math.exp(m), math.exp(m - q * sd / math.sqrt(n)), math.exp(m + q * sd / math.sqrt(n))
bad = [(k, x["status"]) for k, x in R.items() if x["status"] not in ("optimal", "time_limit")]
print("落ちた走:", bad or "なし")
obj = defaultdict(set)
for (a, p, s), x in R.items():
    if x["status"] == "optimal": obj[p].add(round(x["objective"], 6))
print("目的値の食い違い:", {p: v for p, v in obj.items() if len(v) > 1} or "なし")
print("\n| 問題 | 種 | " + " | ".join(f"{a} 秒 / ノード" for a in ALL) + " |\n" + "|---" * (2 + len(ALL)) + "|")
for p in probs:
    for s in seeds:
        c = []
        for a in ALL:
            x = R.get((a, p, s)); c.append("—" if not x else f"{x['time']:.1f}{'' if x['status']=='optimal' else '*'} / {x['nodes']}")
        print(f"| {p} | {s} | " + " | ".join(c) + " |")
print("\n(* は時間切れ)\n")
print("| 腕 | 種 | 組 | 比 | 区間 | 同じ道筋 | 同じ道筋を 1 とした比 | 両方解けた | 解けた数 (腕 / 既定) |\n|---|---|---|---|---|---|---|---|---|")
for a in arms:
    for ss in [[s] for s in seeds] + [seeds]:
        v, v1, ns, sb, sa, sd = [], [], 0, [], 0, 0
        for p in probs:
            for s in ss:
                x, d = R.get((a, p, s)), R.get(("a5", p, s))
                if not x or not d: continue
                lr = math.log(t(x) / t(d)); v.append(lr)
                same = x["status"] == d["status"] and x["nodes"] == d["nodes"]; ns += same
                v1.append(0.0 if same else lr)
                if x["status"] == d["status"] == "optimal": sb.append(lr)
                sa += x["status"] == "optimal"; sd += d["status"] == "optimal"
        if not v: continue
        g, lo, hi = ci(v)
        print(f"| {a} | {'全' if len(ss) > 1 else ss[0]} | {len(v)} | {g:.3f} | [{lo:.3f}, {hi:.3f}] | {ns} | {math.exp(sum(v1)/len(v1)):.3f} | {math.exp(sum(sb)/len(sb)) if sb else float('nan'):.3f} ({len(sb)}) | {sa} / {sd} |")
print("\n問題ごとの良い値 (種ごと、5% 以内は同点で並べる) と、種の間の一致:\n")
print("| 問題 | " + " | ".join(f"種 {s}" for s in seeds) + " | 種に共通 |\n" + "|---" * (2 + len(seeds)) + "|")
for p in probs:
    bs = []
    for s in seeds:
        xs = {a: R[(a, p, s)] for a in ALL if (a, p, s) in R}
        if len(xs) < len(ALL): bs.append(None); continue
        m = min(t(x) for x in xs.values())
        bs.append({a for a, x in xs.items() if t(x) <= 1.05 * m})
    com = set(ALL)
    for b in bs: com &= (b or set())
    if None in bs: com = None
    print(f"| {p} | " + " | ".join("—" if b is None else "・".join(a for a in ALL if a in b) for b in bs) + f" | {'—' if com is None else ('・'.join(a for a in ALL if a in com) or 'なし')} |")
