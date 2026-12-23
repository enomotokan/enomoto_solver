"""gapnow 手順 1: coll2017 (版 1219e19da) の 1T で (秒+10) の比 当方/HiGHS が 2 以上の問題について、v031cmp の coll_t1_* (版 ed6cc9abda) の秒で
今の比を見積もり、手順 2 で回す順と分担を作る。リポジトリの根から: python3 analysis/gapnow_20261223/est.py → est.md・problems.json
- 比の分母 (HiGHS の秒) は coll2017 のもの。ed6cc9abda の秒は別の台 (2.1〜2.8 GHz) のものなので、比の見積もりには台の差が入る。
- 解けない回 (時間切れ・crash) は 600 秒と数えるので、比は下限。"""
import glob, json, math
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
OK = ("optimal", "infeasible")
def load(pat, key):
    o = {}
    for f in sorted(glob.glob(str(A / pat))):
        for l in open(f):
            r = json.loads(l); o[key(r)] = r
    return o
so = lambda r: (r["result"].get("status") or "").lower() in OK
t = lambda r: min(600.0, r["result"].get("time") or 600.0) if so(r) else 600.0
C = load("coll2017_20261219/res_s*.jsonl", lambda r: (r["problem"], r["cfg"]))
V = load("v031cmp_20261223/res_coll_t1_*.jsonl", lambda r: (r["problem"], r["arm"]))
ps = [p for p in sorted({k[0] for k in C}) if so(C[p, "def_t1"]) or so(C[p, "highs_t1"])]
R = {p: (t(C[p, "def_t1"]) + 10) / (t(C[p, "highs_t1"]) + 10) for p in ps}
bad = sorted((p for p in ps if R[p] >= 2), key=lambda p: -R[p])
print(len(ps), len(bad), sum(1.25 <= x < 2 for x in R.values()), sum(x < .5 for x in R.values()))
rows = []
for p in bad:
    h = t(C[p, "highs_t1"]); n = V[p, "tip"]; q = (t(n) + 10) / (h + 10)
    rows.append(dict(problem=p, old=t(C[p, "def_t1"]), highs=h, now=t(n), now_solved=so(n), r_old=R[p], r_now=q, w_old=math.log(R[p]), w_now=math.log(q)))
cls = lambda r: "直った (1.25 未満)" if r["r_now"] < 1.25 else "ほぼ直った (1.25〜1.5)" if r["r_now"] < 1.5 else "縮んだがまだ 1.5 以上" if r["w_now"] < r["w_old"] - math.log(1.25) else "変わらない" if r["w_now"] < r["w_old"] + math.log(1.25) else "悪くなった"
L = ["| 問題 | 12-19 の既定 s | HiGHS s | ed6cc9abda s | 比 12-19 | 比 今の見積もり | 分類 |", "|---|---|---|---|---|---|---|"]
f = lambda x, s: f"{x:.1f}" if s else "600+"
for r in rows: L.append(f"| {r['problem']} | {f(r['old'], r['old'] < 600)} | {r['highs']:.1f} | {f(r['now'], r['now_solved'])} | {r['r_old']:.2f} | {r['r_now']:.2f} | {cls(r)} |")
G = {}
for r in rows: G.setdefault(cls(r), []).append(r)
S = ["| 分類 | 数 | 重み (log 比) の和 12-19 → 今 |", "|---|---|---|"]
for k, v in G.items(): S.append(f"| {k} | {len(v)} | {sum(r['w_old'] for r in v):.2f} → {sum(r['w_now'] for r in v):.2f} |")
S.append(f"| 計 | {len(rows)} | {sum(r['w_old'] for r in rows):.2f} → {sum(r['w_now'] for r in rows):.2f} |")
(D / "est.md").write_text("\n".join(S + [""] + L) + "\n"); print("\n".join(S + [""] + L))
todo = sorted((r for r in rows if r["r_now"] >= 1.5), key=lambda r: -r["w_now"])
json.dump([dict(problem=r["problem"], w=round(r["w_now"], 3), est_s=round(r["now"] + r["highs"], 1)) for r in todo], open(D / "problems.json", "w"), indent=0)
c = 0
for i, r in enumerate(todo): c += r["now"] + r["highs"] + 5; print(i + 1, r["problem"], round(r["r_now"], 2), f"累計 {c / 3600:.2f} h")
