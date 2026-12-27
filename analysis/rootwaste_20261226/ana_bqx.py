"""BINV_KEEP の P58 の外の 6 問 (×1・q1・q2、1T・種 1・120 秒、res_bqx.jsonl、札 bqx_off・bqx_on)。問題ごとに、両方が通った同じラウンド目の根の秒と
ラウンド数、終わりの状態・秒・解。まとめは同じラウンド目の比と、両方解けた組の (秒+10) の比 (幾何平均)"""
import json, math, gzip, re
from pathlib import Path
R = {}
for l in open("res_bqx.jsonl"):
    r = json.loads(l); R[(r["problem"], r["tag"])] = r
def rounds(tag, p):
    t = []
    for l in gzip.open(Path("logs") / f"{tag}_{p}_s1_ours.log.gz", "rt"):
        m = re.match(r"MIP: cut round \d+: \d+ cuts .*\(([0-9.]+)s\)\s*$", l)
        if m: t.append(float(m[1]))
        if l.startswith("MIP: cut loop done"): break
    return t
lr = []; ls = []
for (p, tag) in sorted(R):
    if tag != "bqx_off" or (p, "bqx_on") not in R: continue
    o, n = R[(p, "bqx_off")]["result"], R[(p, "bqx_on")]["result"]
    a, b = rounds("bqx_off", p), rounds("bqx_on", p); k = min(len(a), len(b))
    if k: lr.append(math.log(b[k - 1] / a[k - 1]))
    if o["status"] == n["status"] == "optimal": ls.append(math.log((n["time"] + 10) / (o["time"] + 10)))
    print(f"{p:24} 同じ {k} ラウンド目 {a[k-1] if k else '-'} → {b[k-1] if k else '-'} ({len(a)}/{len(b)})  {o['status'][:4]} {o['time']:.1f} {o['objective']} / {n['status'][:4]} {n['time']:.1f} {n['objective']}")
print(f"同じラウンド目の比 {len(lr)} 組 {math.exp(sum(lr)/max(len(lr),1)):.3f}; 両方解けた {len(ls)} 組の (秒+10) の比 {math.exp(sum(ls)/max(len(ls),1)):.3f}")
