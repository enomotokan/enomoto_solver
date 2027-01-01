"""深さごとの式と列 (HEAD5 の依頼): python depth.py 秒 腕(g を含む) 問題…。節ごとに、強分枝で測った列の一番と式・行の一番 (両側の伸びの積) を比べる。
深さの組ごとに: 両方測った節、式・行が勝った割合、木の大きさの目安 φ (Σ exp(-t g_i / 隙間) = 1 の t) の (列 − 一番) の中央値 (正なら式で木が小さくなる見積もり)、
行・式の強分枝の反復の割合、分けた節 (子の数 ÷ 2) のうち行・式の割合"""
import math, os, subprocess, sys, tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from measure import CACHE, R, mark
import numpy as np
BIN = [(0, 0), (1, 3), (4, 6), (7, 10), (11, 20), (21, 40), (41, 9999)]
def phi(g):
    g = [max(v, 1e-9) for v in g]; a, b = 0.0, math.log(2) / min(g) + 1
    for _ in range(60):
        t = (a + b) / 2; a, b = (t, b) if sum(math.exp(-t * v) for v in g) > 1 else (a, t)
    return b
def go(p, arm, tl, seed="1"):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": seed, "ENOMOTO_MIP_BRROW": arm, "PYTHONPATH": str(R / "python")}
    N = defaultdict(dict); D = {}; I = defaultdict(lambda: [0, 0]); C = defaultdict(lambda: [0, 0])
    with tempfile.TemporaryFile("w+") as f:
        subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(CACHE / f"{p}.mps"), "--time-limit", tl, "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=f, cwd="/"); f.seek(0)
        for l in f:
            w = l.split()
            if l.startswith("BRC ") and len(w) == 9: C[int(w[8]) - 1][w[2] != "-2"] += 1
            if not l.startswith("BRG ") or len(w) != 35: continue
            nd, k, gap, d, it = int(w[1]), w[2] != "-2", float(w[11]), int(w[33]), int(w[34]); D[nd] = d; I[d][k] += it
            g = [min(1.0, 1.0 if c == "1" else max(0.0, float(v)) / gap) if gap < 1e19 else max(0.0, float(v)) for v, c in ((w[7], w[9]), (w[8], w[10]))]; s = max(g[0], 1e-9) * max(g[1], 1e-9)
            if s > N[nd].get(k, (-1,))[0]: N[nd][k] = (s, g, gap < 1e19)
    out = [f"== {p} {arm} {tl}秒 (打ち切り値のある節だけ φ を出す)"]
    for a, b in BIN:
        V = [N[n] for n in N if a <= D[n] <= b and len(N[n]) == 2]; it = [sum(I[d][k] for d in I if a <= d <= b) for k in (0, 1)]; c = [sum(C[d][k] for d in C if a <= d <= b) for k in (0, 1)]
        if not sum(it) and not sum(c): continue
        win = [v[1][0] > v[0][0] * 1.0001 for v in V]; ph = [(phi(v[0][1]), phi(max(v.values(), key=lambda e: e[0])[1])) for v in V if v[0][2]]
        out.append(f"  深さ {a}〜{b}: 両方測った節 {len(V)}、式が勝つ {np.mean(win) if V else float('nan'):.2f}、φ 列 {np.median([x[0] for x in ph]) if ph else float('nan'):.2f} → 一番 {np.median([x[1] for x in ph]) if ph else float('nan'):.2f}、式の反復の割合 {it[1] / max(1, sum(it)):.2f} ({sum(it)})、式で分けた割合 {c[1] / max(1, sum(c)):.3f} ({sum(c) // 2} 節)")
    return "\n".join(out)
if __name__ == "__main__":
    mark("depth"); tl, arm, ps = sys.argv[1], sys.argv[2], sys.argv[3:]
    with ThreadPoolExecutor(4) as ex:
        for t in ex.map(lambda p: go(p, arm, tl), ps): print(t, flush=True)
