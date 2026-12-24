"""天井の見積りの集計: python3 -I analysis/worse031_20261223/ceil_sum.py  (res_ceil.jsonl、比は (秒+10) の PRBEXT=0 / 既定と、良い側 / 既定)"""
import gzip, json, math, re
D = "analysis/worse031_20261223/"
R = {}
for l in open(D + "res_ceil.jsonl"): r = json.loads(l); R[r["problem"], r["seed"], r["arm"]] = r
def pre(p, s, a):  # 木に入る前の前処理 (outer - solve)。出ていなければ空
    m = re.search(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+)", gzip.open(f"{D}logs/{p}_1t_s{s}_{a}.log.gz", "rt", errors="replace").read())
    return f"{float(m[1]) - float(m[2]):.1f}" if m else "-"
T = lambda r: min(r["result"].get("time") or 600, 600.0) if r["result"]["status"] in ("optimal", "infeasible") else 600.0
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v))
rows = []
for (p, s, a) in list(R):
    if a != "tip" or (p, s, "xPRB") not in R: continue
    x, y = R[p, s, "tip"], R[p, s, "xPRB"]; t, u = T(x), T(y); rows.append((p, s, t, u))
    f = lambda r: f"{r['result']['status']} {r['result'].get('time') or 0:.1f} 解 {r['result'].get('objective')} 下界 {r['result'].get('bound')} ノード {r['result'].get('nodes')}"
    print(p, s, "| 前処理", pre(p, s, "tip"), pre(p, s, "xPRB"), "| 既定", f(x), "| PRBEXT=0", f(y), f"| 比 {(u+10)/(t+10):.3f}")
def show(n, q):
    print(f"{n}: {len(q)} 対、解けた {sum(t < 600 for _, _, t, _ in q)} / {sum(u < 600 for *_, u in q)}、PRBEXT=0 / 既定 {gm([(u+10)/(t+10) for _, _, t, u in q]):.3f}、良い側 / 既定 {gm([(min(t, u)+10)/(t+10) for _, _, t, u in q]):.3f}")
show("種 1", [r for r in rows if r[1] == 1])
m = sorted({r[0] for r in rows if r[1] == 2})
for p in m:
    q = [r for r in rows if r[0] == p]; show(p, q)
if m:
    # 問題ごとに良い腕を 1 つ選ぶ (種をまたいで固定)。揺れを拾いにくい
    w = lambda q: min(1.0, gm([(u+10)/(t+10) for _, _, t, u in q]))
    ps = sorted({r[0] for r in rows}); print(f"問題ごとに腕を 1 つに決めた時の理想の上限 ({len(ps)} 問): {gm([w([r for r in rows if r[0] == p]) for p in ps]):.3f}")
    print(f"いつも PRBEXT=0 ({len(ps)} 問): {gm([gm([(r[3]+10)/(r[2]+10) for r in rows if r[0] == p]) for p in ps]):.3f}")
