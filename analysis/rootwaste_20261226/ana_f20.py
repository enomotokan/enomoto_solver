"""VBCLQ_E_ONCE の 1T 種 1 の比べ (res_f20.jsonl、札 f20_off・f20_on)。問題ごとの状態・解・下界・ノード・秒・最初の解と、解けた問題の (秒+10) の比"""
import json, math
R = {}
for l in open("res_f20.jsonl"):
    r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"]] = r["result"]
lr = []
for p, a in R.items():
    if "f20_off" not in a or "f20_on" not in a: continue
    o, n = a["f20_off"], a["f20_on"]
    g = lambda x: f"{x['status'][:4]} {x['objective'] if x['objective'] is None else round(x['objective'],4)} / {round(x['bound'],4) if x['bound'] is not None else None} / {x['nodes']} / {round(x['time'],1)} / {round(x['first_solution_time'] or -1,1)}"
    print(f"| {p} | {g(o)} | {g(n)} |")
    if o["status"] == "optimal" and n["status"] == "optimal": lr.append(math.log((n["time"] + 10) / (o["time"] + 10)))
print(f"両方解けた {len(lr)} 問の (秒+10) の比 {math.exp(sum(lr)/max(len(lr),1)):.3f}")
