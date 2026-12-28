"""res_ab17.jsonl: 待ちの上限に着いた組だけの時間の比 (入 ÷ 切)。組を選ぶのに入の側・切の側・両方・どちらかを使った 4 通り (片側で選ぶと選びの偏りが出る)。python3 capsel.py"""
import json, math
R = {(r["p"], r["s"], r["arm"]): r for r in map(json.loads, open("res_ab17.jsonl"))}
f = lambda r: min(r["result"]["time"], 120) if r["result"]["status"] == "optimal" else 120
c = lambda p, s, a: any("after the wait cap" in n for n in R[p, s, a]["notes"])
for nm, sel in (("入が着いた", lambda o, k: k), ("切が着いた", lambda o, k: o), ("両方", lambda o, k: o and k), ("どちらか", lambda o, k: o or k), ("どちらも着かず", lambda o, k: not (o or k)), ("全部", lambda o, k: True)):
    v = [math.log((f(R[p, s, "cap"]) + 1) / (f(R[p, s, "off"]) + 1)) for p, s, a in R if a == "off" and sel(c(p, s, "off"), c(p, s, "cap")) and "optimal" in (R[p, s, "cap"]["result"]["status"], R[p, s, "off"]["result"]["status"])]
    m = sum(v) / len(v); print(nm, len(v), "比", round(math.exp(m), 3), "対数の標準誤差", round((sum((x - m) ** 2 for x in v) / (len(v) - 1) / len(v)) ** .5, 3))
