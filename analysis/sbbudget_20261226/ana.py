"""def と sbh の比べと sbq_* の表。python3 ana.py"""
import json, math, gzip, re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
R = {}
for l in open("res.jsonl"):
    r = json.loads(l); R[r["problem"], r["seed"], r["tag"]] = r["result"]
def dyn(t, p, s):
    x = gzip.open(f"logs/{t}_{p}_t1_s{s}.log.gz", "rt").read()
    g = {k: int(v) for k, v in re.findall(r'"(sbq_\w+|lp_iters|lp_us)":(\d+)', x)}
    return g
P = sorted({k[0] for k in R})
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v))
print("| 問題 | 秒 def (種1/2/3) | 秒 sbh | 秒+10 の比 [種ごと] | ノードの比 | 下界 def | 下界 sbh | 主 def | 主 sbh |\n|" + "---|" * 9)
allr, S = [], {}
for p in P:
    d = [R[p, s, "def"] for s in (1, 2, 3)]; h = [R[p, s, "sbh"] for s in (1, 2, 3)]
    q = [(b["time"] + 10) / (a["time"] + 10) for a, b in zip(d, h)]; S[p] = q; allr.append(gm(q))
    f = lambda v, k, n=".0f": "/".join(format(x[k] if x[k] is not None else float("nan"), n) + ("*" if k == "time" and x["status"] != "optimal" else "") for x in v)
    print(f"| {p} | {f(d,'time')} | {f(h,'time')} | {gm(q):.3f} [{' '.join(f'{x:.2f}' for x in q)}] | {gm([b['nodes']/a['nodes'] for a,b in zip(d,h)]):.2f} | {f(d,'bound','.7g')} | {f(h,'bound','.7g')} | {f(d,'objective','.7g')} | {f(h,'objective','.7g')} |")
print(f"\n全体の幾何平均 (問題ごと) {gm(allr):.3f}\n")
print("| 問題 | 腕 | 選び | 退化で省く% | 始めから切れ% | 途中で切れ% | しきい値の平均 | 強分枝÷ノード反復 | 強分枝した選び% | 1 位と違う% | ln 伸びの平均 | 伸び÷反復 1000 | 伸びの平均 (1 位と違う時) |\n|" + "---|" * 13)
for p in P:
    for t in ("def", "sbh"):
        D = [dyn(t, p, s) for s in (1, 2, 3)]; d = {k: sum(x.get(k, 0) for x in D) for k in D[0]}; s = max(1, d["sbq_sel"]); n = max(1, d["sbq_node"]); ln = d["sbq_ln_e6"] / 1e6
        print(f"| {p} | {t} | {s} | {100*d['sbq_degen']/s:.0f} | {100*d['sbq_start']/s:.0f} | {100*d['sbq_mid']/s:.0f} | {d['sbq_thr_e3']/1e3/s:.2f} | {d['sbq_iter']/max(1,d['sbq_nodeiter']):.2f} | {100*d['sbq_node']/s:.1f} | {100*d['sbq_chg']/n:.0f} | {ln/max(1,d['sbq_top']):.3f} | {1e3*ln/max(1,d['sbq_iter']):.2f} | {ln/max(1,d['sbq_chg']):.3f} |")
