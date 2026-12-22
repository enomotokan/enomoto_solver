"""gs2 (11 問 × def/rkd × 種 1〜3、1T・300 秒) の表: python analysis/rowkeep_20261222/gs2_sum.py
種 1・2 は res_gs2_GGo5.jsonl、種 3 は res_gs2_s3_HsTC.jsonl。秒の括弧は (秒 + 10) の幾何平均 − 10 (TL は 300 秒)。"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in ("res_gs2_GGo5.jsonl", "res_gs2_s3_HsTC.jsonl"):
    for l in (D / f).read_text().splitlines():
        if l.strip():
            e = json.loads(l); R[(e["problem"], e["cfg"], e["seed"])] = e["result"]
PROBS = ["nexp-150-20-8-5", "beasleyC3", "neos-933966", "neos-1171448", "swath3",
         "neos-3627168-kasai", "neos-2978193-inde", "seymour1", "neos-1582420", "satellites2-60-fs", "csched008"]
SEEDS = (1, 2, 3)


def sg(ts):
    return math.exp(sum(math.log(min(t, 300) + 10) for t in ts) / len(ts)) - 10


def cell(p, c):
    rs = [R.get((p, c, s)) for s in SEEDS]
    if any(r is None for r in rs): return "-", "-", "-"
    t = " / ".join("TL" if r["status"] == "time_limit" else f"{r['time']:.1f}" for r in rs) + f" ({sg([r['time'] for r in rs]):.1f})"
    n = " / ".join(str(r["nodes"]) for r in rs)
    rb = " / ".join(f"{r['root_bound']:.6g}" if r.get("root_bound") is not None else "-" for r in rs)
    return t, n, rb


print("| 問題 | def 秒 | rkd 秒 | def ノード | rkd ノード | def 根下界 | rkd 根下界 |")
print("|---|---|---|---|---|---|---|")
for p in PROBS:
    a, b = cell(p, "def_t1"), cell(p, "rkd_t1")
    print(f"| {p} | {a[0]} | {b[0]} | {a[1]} | {b[1]} | {a[2]} | {b[2]} |")
print()
for c in ("def_t1", "rkd_t1"):
    rs = [R[(p, c, s)] for p in PROBS for s in SEEDS if (p, c, s) in R]
    sol = sum(r["status"] in ("optimal", "infeasible") for r in rs)
    print(f"- {c}: {len(rs)} 本、解けた {sol}、(秒 + 10) の幾何平均 − 10 = {sg([r['time'] for r in rs]):.1f}")
print()
print("時間切れの回の最後の上界 / 下界 (種 1 / 2 / 3):")
for p in PROBS:
    for c in ("def_t1", "rkd_t1"):
        rs = [R.get((p, c, s)) for s in SEEDS]
        if any(r is not None and r["status"] == "time_limit" for r in rs):
            print(f"- {p} {c}: " + " / ".join("-" if r is None else ("解" if r["status"] != "time_limit" else f"{r.get('objective')} / {r.get('bound')}") for r in rs))
