# cp_cmp.py の結果を問題・種ごとに 既定/印 で並べ、印が働いて両方解けた組の時間比の幾何平均を出す。
import json, sys, math
rows = [json.loads(l) for l in open(sys.argv[1])]
d = {}
for r in rows: d.setdefault((r["problem"], r["seed"]), {})[r["zk"]] = r
lr = []
print(f"{'問題':22s} 種 働く  既定(状態 秒 節) / 印あり(状態 秒 節)")
for (p, s), v in d.items():
    K = next(k for k in v if k != "0") if len(v) > 1 else None
    if "0" not in v or K is None: continue
    a, b = v["0"]["result"], v[K]["result"]
    f = lambda x: f"{x['status'][:8]:8s} {x['time']:7.1f} {x['nodes']:7d} gap-ish obj={x['objective']} bd={x['bound']}" if x else "None"
    print(f"{p:22s} {s}  {str(v[K]["fired"])[0]}  {f(a)} / {f(b)}")
    if a and b and a["status"] == "optimal" and b["status"] == "optimal" and v[K]["fired"]:
        lr.append(math.log(max(b["time"], 0.1) / max(a["time"], 0.1)))
if lr: print(f"働いて両方解けた {len(lr)} 組の時間比 (印あり/既定) 幾何平均 {math.exp(sum(lr)/len(lr)):.3f}, 範囲 {math.exp(min(lr)):.2f}-{math.exp(max(lr)):.2f}")
