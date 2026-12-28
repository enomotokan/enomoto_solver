"""q7・q8 を足したときの幅の見込み。python3 pow78.py > pow78.txt
res_conf_t1.jsonl の問題ごとの q5・q6 の差から「並びの揺れ」の分散を出し、主の値の問題単位の分散から引いて、q の並びを 2 → 4 にした幅を見積もる。
主の値は今と同じ重み (×1 に 1/3、q の並びの平均に 2/3) に固定した場合と、5 通りの単純な平均の場合を出す。"""
import json, math
R = {(r["tag"][3:], r["problem"]): r for r in map(json.loads, open("res_conf_t1.jsonl"))}
s = lambda r: math.log((r["result"]["time"] if r["result"]["status"].lower() == "optimal" else r["tl"]) + 10)
P = sorted({q.split("__")[0] for _, q in R}); d = lambda p, x: s(R["h", p + x]) - s(R["def", p + x])
D = [(d(p, ""), d(p, "__q5"), d(p, "__q6")) for p in P]; n = len(D)
mean = lambda v: sum(v) / len(v); var = lambda v: sum((x - mean(v)) ** 2 for x in v) / (len(v) - 1)
vq = mean([(b - c) ** 2 / 2 for _, b, c in D]); m = [mean(t) for t in D]; v3 = var(m)
print(f"問題 {n} 並びの揺れの標準偏差 {vq**.5:.3f} 主の値の標準誤差 {(v3/n)**.5:.4f}")
def show(nm, se, c): print(f"{nm}: 見込みの幅 ±{100*1.96*se:.1f}% 値が同じなら [{math.exp(c-1.96*se):.3f}, {math.exp(c+1.96*se):.3f}]")
show("今 (3 通り)", (v3 / n) ** .5, mean(m))
show("q7・q8 を足す、重みは今と同じ", ((v3 - (4 / 9) * vq * (1 / 2 - 1 / 4)) / n) ** .5, mean(m))
m5 = [0.2 * a + 0.4 * (b + c) for a, b, c in D]
show("q7・q8 を足す、5 通りの単純な平均", ((var(m5) - .64 * vq * (1 / 2 - 1 / 4)) / n) ** .5, mean(m5))
