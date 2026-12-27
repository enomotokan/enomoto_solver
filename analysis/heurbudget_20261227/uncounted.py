"""手間に数えない仕事の量: 根の解探しごとの CPU 秒 − 手間の秒 (正の分だけ)。python3 uncounted.py (res_scan.jsonl)"""
import json, statistics as st
H = {}; P = {}
for l in open("res_scan.jsonl"):
    d = json.loads(l)
    for r in d["rows"]:
        f = r.split("\t")
        if f[0] != "RHBUD": continue
        tk, cpu = float(f[4]), float(f[5]); e = max(0.0, cpu - tk)
        H.setdefault(f[1], []).append((e, tk, cpu, d["problem"])); P.setdefault(d["problem"], [0, 0, 0]); q = P[d["problem"]]; q[0] += e; q[1] += tk; q[2] += cpu
print("| 解探し | 本数 | CPU 秒の和 | 手間の秒の和 | 数え漏れの和 | 1 秒を越える漏れの問題数 | 一番大きい問題 (漏れ / 手間 / CPU) |\n|---|---|---|---|---|---|---|")
for h, v in sorted(H.items(), key=lambda t: -sum(x[0] for x in t[1])):
    s = sum(x[0] for x in v); m = max(v)
    if s < 1: continue
    print(f"| {h} | {len(v)} | {sum(x[2] for x in v):.1f} | {sum(x[1] for x in v):.1f} | {s:.1f} | {sum(x[0] > 1 for x in v)} | {m[3]} ({m[0]:.1f} / {m[1]:.1f} / {m[2]:.1f}) |")
T = [sum(q[i] for q in P.values()) for i in range(3)]
print(f"\n全体: CPU {T[2]:.0f} 秒、手間 {T[1]:.0f} 秒、漏れ (正の分) {T[0]:.0f} 秒、{len(P)} 問\n\n| 問題 | 漏れ | 手間の秒 | CPU 秒 |\n|---|---|---|---|")
for p, q in sorted(P.items(), key=lambda t: -t[1][0])[:20]: print(f"| {p} | {q[0]:.1f} | {q[1]:.1f} | {q[2]:.1f} |")
