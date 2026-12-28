"""4T の机上の合成: 門 h が開いたら s、閉じたら既定。python3 synth_hs4.py > synth_hs4.txt
記録は ../reorder_20261227/res_p4r_t4.jsonl (GU3W、P58 の ×1・q1・q2、4T・種 1・300 秒)。門の判断は 1T と同じ decide_h.json (並びだけで決まる)。
比は (秒+10) の幾何平均、95% は問題単位の選び直し。4T の揺れの目安: s が元のままにした組 (既定と同じ計算) の s ÷ 既定。"""
import gzip, json, math, random, re
from pathlib import Path
L = Path(__file__).resolve().parents[1] / "removeC_20261224" / "logs"
ok = lambda r: r["result"]["status"].lower() == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
H = json.load(open("decide_h.json")); R = {(r["tag"][4:], r["problem"]): r for r in map(json.loads, open("../reorder_20261227/res_p4r_t4.jsonl"))}
Q = sorted(q for t, q in R if t == "def" and ("s", q) in R)
for q in Q: R["hs", q] = R["def" if H[q] == "original" else "s", q]
def ratio(a, b, qs):
    g = {}
    for q in qs: g.setdefault(q.split("__")[0], []).append(math.log((sec(R[a, q]) + 10) / (sec(R[b, q]) + 10)))
    m = [sum(v) / len(v) for v in g.values()]; n = len(m); rnd = random.Random(1)
    if not n: return "-"
    bs = sorted(sum(m[rnd.randrange(n)] for _ in m) / n for _ in range(10000))
    return f"{math.exp(sum(m)/n):.3f} [{math.exp(bs[249]):.3f}, {math.exp(bs[9749]):.3f}] 組 {len(qs)} 解けた {sum(ok(R[b, q]) for q in qs)}→{sum(ok(R[a, q]) for q in qs)}"
V = {"×1": [q for q in Q if "__" not in q], "q1・q2": [q for q in Q if "__" in q], "3 通り": Q}
print("組", len(Q))
for a, b in (("hs", "def"), ("s", "def"), ("hs", "s")): print(f"{a} / {b}: " + " | ".join(f"{k} {ratio(a, b, v)}" for k, v in V.items()))
kept = []
for q in Q:
    try: t = gzip.open(L / f"p4r_s_{q}_s1.log.gz", "rt").read()
    except FileNotFoundError: continue
    if re.search(r"REORDER s:.*use original", t): kept.append(q)
print("揺れの目安 (s が元のままにした組の s / 既定)", ratio("s", "def", kept) if kept else "ログなし")
print("門が閉じた組の s / 既定", ratio("s", "def", [q for q in Q if H[q] == "original"]))
print("門が開いた組の s / 既定", ratio("s", "def", [q for q in Q if H[q] != "original"]))
for k, v in V.items(): print(k, "門が開いた", sum(H[q] != "original" for q in v), "/", len(v))
