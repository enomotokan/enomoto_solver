"""BINV_KEEP の比べ (res_bk.jsonl、札 bk_off・bk_on)。問題・種ごとに: 根のカットのループの終わりの時刻 (最初の `cut loop done` の前の最後のラウンドの秒)・
ラウンド数・解・下界・ノード。解けた組の (秒+10) の比と、根の終わりの時刻の比"""
import gzip, json, math, re, sys
from pathlib import Path
res = sys.argv[1] if len(sys.argv) > 1 else "res_bk.jsonl"
R = {}
for l in open(res):
    r = json.loads(l)
    if r["tag"] in ("bk_off", "bk_on"): R[(r["problem"], r["seed"], r["tag"])] = r
def root(tag, p, s):
    f = Path("logs") / f"{tag}_{p}_s{s}_ours.log.gz"
    if not f.exists(): return None, 0
    t, n = None, 0
    for l in gzip.open(f, "rt"):
        m = re.match(r"MIP: cut round \d+: \d+ cuts .*\(([0-9.]+)s\)\s*$", l)
        if m: t = float(m[1]); n += 1
        if l.startswith("MIP: cut loop done"): break
    return t, n
lr, lt = [], []
for (p, s, tag) in sorted(R):
    if tag != "bk_off" or (p, s, "bk_on") not in R: continue
    o, n = R[(p, s, "bk_off")]["result"], R[(p, s, "bk_on")]["result"]
    (to, no), (tn, nn) = root("bk_off", p, s), root("bk_on", p, s)
    f = lambda x: f"{x['status'][:4]} {x['objective'] if x['objective'] is None else round(x['objective'], 4)} / {round(x['bound'], 4)} / {x['nodes']} / {round(x['time'], 1)}"
    print(f"| {p} | {s} | {to} ({no}) | {tn} ({nn}) | {f(o)} | {f(n)} |")
    if to and tn: lt.append(math.log(tn / to))
    if o["status"] == n["status"] == "optimal": lr.append(math.log((n["time"] + 10) / (o["time"] + 10)))
print(f"根のループの終わりの時刻の比 (幾何平均、{len(lt)} 組) {math.exp(sum(lt)/max(len(lt),1)):.3f}; 両方解けた {len(lr)} 組の (秒+10) の比 {math.exp(sum(lr)/max(len(lr),1)):.3f}")
