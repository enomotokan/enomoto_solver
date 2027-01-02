"""走の表: python3 tabr.py <jsonl> [元の腕] [work | time]。(手間 + 1) か (秒 + 10) の比の幾何平均を問題ごとと全体で。解けなかった走は上限の値"""
import json, math, sys
from collections import defaultdict
R = {}; f = sys.argv[1]; b = sys.argv[2] if len(sys.argv) > 2 else "def"; k = sys.argv[3] if len(sys.argv) > 3 else "time"; ad = 10 if k == "time" else 1
for l in open(f): r = json.loads(l); R[r["p"], r["q"], r["arm"]] = r
R = {x: r for x, r in R.items() if k == "time" or r.get("work") or r.get("status") not in ("optimal", "infeasible")}  # 手間の行が出ない走 (終わり方による) は比べから外す
A = list(dict.fromkeys(a for *_, a in R)); J = list(dict.fromkeys((p, q) for p, q, _ in R)); gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)) if v else float("nan")
val = lambda r: (r.get(k) or 0) if r.get("status") in ("optimal", "infeasible") else (r["tl"] if k == "time" else max(r.get("work") or 0, 1e-9))
mk = lambda r: "" if r.get("status") in ("optimal", "infeasible") else f"*({r.get('objective')}/{r.get('bound') and round(r['bound'], 3)})"
T = {a: defaultdict(list) for a in A}
for p in dict.fromkeys(p for p, _ in J):
    print(p)
    for q in [q for x, q in J if x == p]:
        if (p, q, b) not in R: continue
        print("  ", q, *(f"{a} {val(R[p, q, a]):.1f}{mk(R[p, q, a])}" + (f" n{R[p, q, a].get('nodes')}") for a in A if (p, q, a) in R))
        for a in A:
            if (p, q, a) in R: T[a][p].append((val(R[p, q, a]) + ad) / (val(R[p, q, b]) + ad))
    print("   比", *(f"{a} {gm(T[a][p]):.3f}" for a in A if a != b))
o = defaultdict(set)
for (p, q, a), r in R.items():
    if r.get("status") == "optimal": o[p].add(round(r["objective"], 3))
print("全体", *(f"{a} {gm([gm(v) for v in T[a].values() if v]):.3f} ({len(T[a])} 問)" for a in A if a != b)); print("最適の値が割れた問題:", {p: v for p, v in o.items() if max(v) - min(v) > 2e-4 * max(1, abs(max(v)))}); print("例外:", [(k, r["status"]) for k, r in R.items() if r["status"] in ("crash",) or r.get("rc") == "hang"])
