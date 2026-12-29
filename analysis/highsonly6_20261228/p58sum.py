# p58rc.jsonl の集計: 判定が替わった問題の時間の比 (+1 秒)、切の走で見送った後の木が 2 秒未満の問題での損の合計。使い方: python3 p58sum.py T [q] [版の頭] [腕 (既定 on = r、ra・ru も)]
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).parent; T = int(sys.argv[1]); Q = int(sys.argv[2]) if len(sys.argv) > 2 else 0; V = sys.argv[3] if len(sys.argv) > 3 else "36ac85"; A = sys.argv[4] if len(sys.argv) > 4 else "on"; R = {(r["p"], r["s"], r["who"]): r for r in map(json.loads, open(D / "p58rc.jsonl")) if r["t"] == T and r.get("q", 0) == Q and r["src"].startswith(V)}
def tree(p, s):  # 切の走: 見送った最後の根からの木の秒
    x = gzip.open(D / f"logs_p58rc/{V[:6]}_{p}{f'_q{Q}' if Q else ''}_t{T}_s{s}_off.log.gz", "rt").read(); m = re.search(r"TRSTAT: tree start outer (\S+)", x)
    return max(R[p, s, "off"]["time"] - float(m[1]), 0.0) if m else 0.0
g = []; loss = 0.0
for (p, s, w), a in sorted(R.items()):
    if w != A or (p, s, "off") not in R: continue
    b = R[p, s, "off"]; q = (a["time"] + 1) / (b["time"] + 1); g.append(q); t = tree(p, s)
    if t < 2: loss += a["time"] - b["time"]
    print(f"{p:22} 種{s} 切 {b['time']:7.2f} ({b['status'][:7]}, 再 {b['nrst']}) 入 {a['time']:7.2f} ({a['status'][:7]}, 再 {a['nrst']}) 比 {q:.3f} 切の木 {t:.2f}")
on = [r for (p, s, w), r in R.items() if w == A and s == 1]; k = len({p for (p, s, w) in R if w == "off"})
G = math.exp(sum(map(math.log, g)) / len(g)) if g else 1
print(f"{T}T: 流した {len(on)} 問、判定が替わった {k} 問、比 (幾何平均 +1 秒) {G:.3f}、全体に直すと {G ** (k / 58):.4f}、木が 2 秒未満の組の差の合計 {loss:+.2f} 秒、時間切れ {sum(r['status'] == 'time_limit' for r in on)}")
