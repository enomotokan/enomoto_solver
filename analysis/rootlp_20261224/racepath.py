"""res_racepath.jsonl を、最初の根の LP でどの走者が答えたか (内点法か単体法か、ログから) で分けて、解けるまでの秒とノードを並べる"""
import collections, gzip, json, math, re, statistics as st
from pathlib import Path
D = Path(__file__).resolve().parent; R = collections.defaultdict(lambda: collections.defaultdict(list))
for l in open(D / "res_racepath.jsonl"):
    r = json.loads(l); x = r["result"]; s = gzip.open(D.parent / f"lcgol_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}_t4_ours.log.gz", "rt").read()
    m = re.search(r"solving the root LP(.*?)root LP work", s, re.S); w = "?" if not m else "内点法" if "ipm_crossover won" in m[1] else "単体法"
    R[r["problem"]][w].append((x.get("time"), x.get("nodes"), x.get("root_bound"), x["status"]))
for p, d in sorted(R.items()):
    for w, v in sorted(d.items()):
        t = [a[0] for a in v]; print(f"{p:16} {w} {len(v)} 本 秒の中央値 {st.median(t):.2f} ({min(t):.2f}〜{max(t):.2f}) ノード {st.median(a[1] for a in v):.0f} ({min(a[1] for a in v)}〜{max(a[1] for a in v)}) 状態 {dict(collections.Counter(a[3] for a in v))}")
    if len(d) >= 2 and all(k in d for k in ("内点法", "単体法")):
        g = lambda v: [math.log(a[0] + 1) for a in v]; a, b = g(d["内点法"]), g(d["単体法"])
        sd = math.sqrt((st.pvariance(a) + st.pvariance(b)) / 2); print(f"{'':16} (秒+1) の比 内点法/単体法 {math.exp(st.mean(a) - st.mean(b)):.2f}、同じ走者どうしの揺れ (標準偏差) 倍率 {math.exp(sd):.2f}")
