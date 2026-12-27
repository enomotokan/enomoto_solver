"""双対の段の CPU 秒を、手間の生の数 (lp・lpit・lu・lum) に当てはめ、どの数が数えすぎかを見る (重みの提案ではない)。python3 fit_lp.py"""
import gzip, json, glob, re, math, statistics as st
import numpy as np
R = []
for f in ("../ticksec_20261225/ts2_p58.jsonl", "../ticksec_20261225/ts2_heavy.jsonl"):
    for l in open(f):
        r = json.loads(l); c = 0; x = np.zeros(15)
        for k, v in (r["tk"] or {}).items():
            if k.split(":")[-1] in ("dual",): c += v[1]; x += np.array(v[5])
        if c > 1: R.append((r["problem"], c, x, 0))
for f in sorted(glob.glob("logs/tk2_*.gz")):
    t = gzip.open(f, "rt").read(); m = re.findall(r"^TKSCAN (\{.*\})", t, re.M)
    v = max((json.loads(z)["dual"] for z in m if "\"dual\"" in z), key=lambda e: e[1]); R.append((f.split("tk2_")[1].split("_s1")[0], v[1], np.array(v[5]), 1))
W = np.array([3.48, 9063, 2.11, 2.11]); IX = [0, 6, 7, 8]
print("| 問題 | CPU | 手間 | 手間÷CPU | lp | 反復 | lu | lum |\n|---|---|---|---|---|---|---|---|")
for p, c, x, s in R:
    if not s: continue
    q = x[IX] * W * 1e-9; print(f"| {p} | {c:.1f} | {q.sum():.1f} | {q.sum()/c:.2f} | {q[0]:.1f} | {q[1]:.1f} | {q[2]:.1f} | {q[3]:.1f} |")
def nn(A, y):
    M = A / y[:, None]; use = list(range(A.shape[1]))
    while True:
        w = np.linalg.lstsq(M[:, use], np.ones(len(y)), rcond=None)[0]
        if (w >= 0).all(): break
        use.pop(int(np.argmin(w)))
    z = np.zeros(A.shape[1]); z[use] = w; return z
for nm, S in (("P58+重い問題", [r for r in R if not r[3]]), ("足して 7 問も", R)):
    y = np.array([r[1] for r in S]); A = np.array([r[2][IX] for r in S]) * 1e-9
    for lab, w in (("今の重み", W), ("当てはめ", nn(A, y))):
        q = np.log((A @ w) / y); print(f"{nm} {len(S)} 問 {lab} lp・lpit・lu・lum = {np.round(w,2).tolist()}: log の標準偏差 {q.std():.2f}、中央 {math.exp(np.median(q)):.2f}、最大 {math.exp(q.max()):.2f}")
