"""DOMROWMAP の比べの集計。python3 dom_ana.py res.jsonl... [--all]  (同じスレッド数・種ごとに def と drm を組にする)
比 = (drm 秒 + 10)/(def 秒 + 10) の相乗平均 (時間切れは 300 秒)。「同じ道筋」= 状態・ノード数・目的値が同じ組 (1T だけで見る)、
「1 とみた比」はその組を 1 とした比。--all で全部の組、なければ道筋の違う組だけを表に出す。"""
import gzip, json, math, random, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; R = {}
for f in [a for a in sys.argv[1:] if a != "--all"]:
    for r in map(json.loads, open(f)): R[(r["threads"], r["seed"], r["problem"], r["tag"].split("_")[-1])] = r
OK = ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or 300, 300) if r["result"]["status"] in OK else 300
def cuts(r):
    f = D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}{'' if r['threads'] == 1 else '_t%d' % r['threads']}_ours.log.gz"
    m = re.findall(r"ROWSYMH dom: solvers usable (\d+) .*? cuts (\d+)", gzip.open(f, "rt", errors="replace").read()) if f.exists() else []
    return "/".join(m[-1]) if m else "-"
def gm(x): return math.exp(sum(x) / len(x))
random.seed(1)
print("| スレッド | 種 | 問題 | def 状態 秒 ノード | drm 状態 秒 ノード | 使えた/カット def → drm |\n|---|---|---|---|---|---|")
S = {}
for (th, s, p, a) in sorted(R):
    if a != "drm" or (th, s, p, "def") not in R: continue
    d, g = R[(th, s, p, "def")], R[(th, s, p, "drm")]; x, y = d["result"], g["result"]
    same = th == 1 and x["status"] == y["status"] and x["status"] in OK and x.get("nodes") == y.get("nodes") and x.get("objective") == y.get("objective")
    mis = x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-6 * max(1, abs(x["objective"]))
    lr = math.log((t(g) + 10) / (t(d) + 10)); S.setdefault((th, s), []).append((p, lr, same, x["status"] in OK, y["status"] in OK, mis))
    if "--all" in sys.argv or not same or mis:
        print(f"| {th}T | {s} | {p} | {x['status']} {x.get('time') or 0:.1f} {x.get('nodes')} | {y['status']} {y.get('time') or 0:.1f} {y.get('nodes')} | {cuts(d)} → {cuts(g)}{' 値が違う' if mis else ''} |")
print("\n| スレッド | 種 | 組 (同じ道筋) | 解けた def / drm | 比 | 95% 区間 | 同じ道筋を 1 とみた比 | 値の食い違い |\n|---|---|---|---|---|---|---|---|")
def line(th, s, v):
    by = {}
    for p, lr, *_ in v: by.setdefault(p, []).append(lr)
    ps = list(by); b = sorted(gm([x for p in random.choices(ps, k=len(ps)) for x in by[p]]) for _ in range(2000))
    print(f"| {th}T | {s} | {len(v)} ({sum(x[2] for x in v)}) | {sum(x[3] for x in v)} / {sum(x[4] for x in v)} | {gm([x[1] for x in v]):.4f} | {b[50]:.3f}〜{b[1949]:.3f} | {gm([0 if x[2] else x[1] for x in v]):.4f} | {sum(x[5] for x in v)} |")
for th in sorted({k[0] for k in S}):
    for (a, s), v in sorted(S.items()):
        if a == th: line(th, s, v)
    if len([k for k in S if k[0] == th]) > 1: line(th, "まとめ", [x for k, v in S.items() if k[0] == th for x in v])
