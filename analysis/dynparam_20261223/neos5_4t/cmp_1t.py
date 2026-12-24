#!/usr/bin/env python3
"""退化の重みの 4 つの形 (t・sig = 前の形・z・k) を 18 問の 1T 種 8・9 で比べる (4 本並列なので秒は目安)。cmp_1t.py 結果.jsonl
比は (秒 + 10)。z の値はログの終わりの「目的値が動かなかった観測の割合」(z の走、種ごと)。"""
import gzip, json, math, random, re, sys
from pathlib import Path
L = Path(__file__).resolve().parents[1] / "logs"; R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); x = r["result"]; R[r["tag"][3:], r["problem"], r["seed"]] = (min(x["time"], r["tl"]) if x.get("status") == "optimal" else r["tl"], x.get("nodes"), x.get("objective"), x.get("status"))
A = ["sig", "t", "z", "k"]; P = list(dict.fromkeys(k[1] for k in R)); S = sorted({k[2] for k in R})
def rat(a, b, p): return sum(math.log((R[a, p, s][0] + 10) / (R[b, p, s][0] + 10)) for s in S) / len(S)
def ci(v):
    q = random.Random(0); m = sorted(sum(q.choices(v, k=len(v))) / len(v) for _ in range(4000))
    return "%.3f [%.3f, %.3f]" % (math.exp(sum(v) / len(v)), math.exp(m[100]), math.exp(m[3899]))
for p in P:
    w = []
    for s in S:
        m = re.findall(r"mean dual degeneracy ([\d.]+), weight \S+ zero-gain observations ([\d.]+)", gzip.open(L / f"dw_z_{p}_s{s}_ours.log.gz", "rt").read()); w.append("%s/%s" % m[-1] if m else "-")
    print("%-18s 退化/動かず %s | %s" % (p, " ".join(w), " | ".join("%s %s" % (a, " ".join("%5.1f%s" % (R[a, p, s][0], "" if R[a, p, s][3] == "optimal" else "*") for s in S)) for a in A)))
    o = [R[a, p, s][2] for a in A for s in S if R[a, p, s][3] == "optimal"]
    if o and max(o) - min(o) > 1e-6 * max(1, abs(o[0])): print("  目的値が違う", o)
for a in A: print(a, "解けた", sum(R[a, p, s][3] == "optimal" for p in P for s in S), "÷sig", ci([rat(a, "sig", p) for p in P]), "÷t", ci([rat(a, "t", p) for p in P]))
