"""res.jsonl の集計 (RSTNB の nb 対 def)。python3 ana.py [スレッド数] [res ファイル] [ログの場所]
- 問題ごとの秒 (種 1〜3、時間切れは上限)。比は (秒+10) の相乗平均、95% 区間は問題を引き直す bootstrap (2000 回、乱数の種 1)。
- 「58 問に直した比」: 再スタートのない問題 (道筋が同じ) の比を 1 として 58 問で割り直す (P58 にない pg5_34 は除く)。
- ログから、再スタートごとの持ち込んだカット・再スタートの後の行・列 (CUTMIX)・前処理の後の固定した整数列 (SHRINK presolve end)。"""
import gzip, json, math, random, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
TH = int(sys.argv[1]) if len(sys.argv) > 1 else 1
R = [json.loads(l) for l in open(D / (sys.argv[2] if len(sys.argv) > 2 else "res.jsonl"))]
LOGD = D / (sys.argv[3] if len(sys.argv) > 3 else "logs")
t = defaultdict(dict)
for r in R:
    if r["threads"] != TH: continue
    res = r["result"]; tl = r["tl"]
    s = res.get("time", tl) if res.get("status") == "optimal" else tl
    t[r["problem"]][(r["arm"], r["seed"])] = (min(s, tl), res.get("status"), res.get("objective"))
rows = []
print(f"| 問題 ({TH}T) | def (種 1/2/3) | nb (種 1/2/3) | 比 |\n|---|---|---|---|")
for p, d in sorted(t.items()):
    seeds = sorted({s for (_, s) in d if ("def", s) in d and ("nb", s) in d})
    if not seeds: continue
    lr = [math.log((d[("nb", s)][0] + 10) / (d[("def", s)][0] + 10)) for s in seeds]
    rows.append((p, sum(lr) / len(lr)))
    f = lambda a: " / ".join(f"{d[(a, s)][0]:.1f}" + ("" if d[(a, s)][1] == "optimal" else "*") for s in seeds)
    print(f"| {p} | {f('def')} | {f('nb')} | {math.exp(sum(lr) / len(lr)):.3f} |")
def boot(vals, n_total=None):
    random.seed(1); N = n_total or len(vals); est = []
    pad = [0.0] * (N - len(vals))
    allv = vals + pad
    for _ in range(2000):
        smp = [random.choice(allv) for _ in allv]
        est.append(math.exp(sum(smp) / N))
    est.sort()
    return math.exp(sum(allv) / N), est[50], est[1949]
moved = [v for p, v in rows if abs(v) > 1e-12]
p58 = [v for p, v in rows if p != "pg5_34"]
if moved:
    g, lo, hi = boot(moved); print(f"\n動いた {len(moved)} 問の比 {g:.3f} (95% 区間 {lo:.3f}〜{hi:.3f})")
if p58:
    g, lo, hi = boot(p58, 58); print(f"58 問に直した比 {g:.3f} (95% 区間 {lo:.3f}〜{hi:.3f})  (* は時間切れ)")
RS = re.compile(r"MIP: restart (\d+) \(.*?, (\d+) cuts kept\)")
CM = re.compile(r"CUTMIX types restarts (\d+) m (\d+) n (\d+)")
SH = re.compile(r"SHRINK presolve end: restart (\d+), .*?fixed integer columns (\d+), free columns (\d+) of (\d+)")
NPS = re.compile(r"\"nodes\": (\d+), \"time\": ([\d.]+)")
print(f"\n| 問題 ({TH}T) 種 | 腕 | 再スタート: 持ち込んだカット | 元の行 (再スタートごと) | 列 | 前処理の後の固定した整数列 | ノード / 秒 |\n|---|---|---|---|---|---|---|")
for p in sorted(t):
    for s in (1, 2, 3):
        for a in ("def", "nb"):
            f = LOGD / f"{p}_{a}_t{TH}_s{s}.log.gz"
            if not f.exists(): continue
            L = gzip.open(f, "rt", errors="replace").read()
            ks = [m[2] for m in RS.finditer(L)]
            if not ks: continue
            ms = {}; ns = {}
            for m in CM.finditer(L): ms.setdefault(m[1], m[2]); ns.setdefault(m[1], m[3])
            sh = {}
            for m in SH.finditer(L): sh[m[1]] = m[2]
            m = NPS.search(L)
            nps = f"{int(m[1]) / max(float(m[2]), 1e-9):.0f}" if m else "—"
            print(f"| {p} {s} | {a} | {', '.join(ks)} | {' → '.join(ms[k] for k in sorted(ms))} | {' → '.join(ns[k] for k in sorted(ns))} | {' → '.join(sh[k] for k in sorted(sh))} | {nps} |")
