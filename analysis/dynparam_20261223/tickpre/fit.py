"""`ENOMOTO_MIP_TICKFILL` の `p` の重みの当てはめ (tickpre.md)。
python3 fit.py <scan の jsonl ...>。scan.py (analysis/tickscan_20261224) を `ENOMOTO_MIP_TICKFILL=csdp` (重み 0) で回した結果を読み、
段ごとに「正味の CPU 秒 − 今の手間の秒」を段の数 (1〜2 種類) の重み付きの和で近づける (非負の最小二乗。reduce だけは負の 1 つの重み)。
主の求解とサブ MIP (`s:`) の段を両方使う。重みは ns / 1 単位。出した重みで直した後の比 (CPU 秒 ÷ 手間の秒) も出す。"""
import json, os, statistics, sys

# 段 → 数の種類 (ticks.rs の PX_NAMES の番号)
STAGE = {"probe": [0, 7, 10], "reduce": [1], "sym": [2, 8], "clqext": [3, 9], "build": [4], "coef_merge": [5], "hnfpre": [6]}
NAMES = ["probe", "reduce", "sym", "clqext", "build", "coef", "hnf", "probe_n", "sym_n", "clqext_n", "enum"]
rows = {s: [] for s in STAGE}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l)
        for k, v in (r["tk"] or {}).items():
            s = k[2:] if k.startswith("s:") else k
            if s in STAGE and len(v) > 5:
                rows[s].append((r["problem"] + (" (s)" if k.startswith("s:") else ""), v[1], v[2], [v[5 + i] for i in STAGE[s]]))


def solve(A, b):
    """小さい連立 1 次方程式 (ガウスの消去)。特異なら None"""
    n = len(b); M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c]))
        if abs(M[p][c]) < 1e-300:
            return None
        M[c], M[p] = M[p], M[c]
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [a - f * bb for a, bb in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]


def fit(xs, nk, neg):
    """Σ q (y − Σ w x)² を最小にする w (非負。neg なら 1 つの重みの符号を問わない)。y = CPU − 手間 (秒)。
    q は 1 件ごとの重み: 既定は 1 (秒の大きい問題が決める)、`REL=1` なら 1 / max(CPU, 0.05) (比のずれをそろえる)"""
    rel = os.environ.get("REL") == "1"
    y = [x[1] - x[2] for x in xs]
    X = [x[3] for x in xs]
    q = [1.0 / max(x[1], 0.05) if rel else 1.0 for x in xs]
    best = None
    for mask in range(1, 1 << nk):
        ks = [k for k in range(nk) if mask >> k & 1]
        A = [[sum(qi * a[i] * a[j] for qi, a in zip(q, X)) for j in ks] for i in ks]
        b = [sum(qi * a[i] * yy for qi, a, yy in zip(q, X, y)) for i in ks]
        w = solve(A, b)
        if w is None or (not neg and any(v < 0 for v in w)):
            continue
        ww = [0.0] * nk
        for k, v in zip(ks, w):
            ww[k] = v
        e = sum(qi * (yy - sum(wi * ai for wi, ai in zip(ww, a))) ** 2 for qi, a, yy in zip(q, X, y))
        if best is None or e < best[0]:
            best = (e, ww)
    return best[1] if best else [0.0] * nk


out = {}
for s, xs in rows.items():
    xs = [x for x in xs if sum(x[3]) > 0]
    if not xs:
        continue
    nk = len(STAGE[s])
    c = sum(x[1] for x in xs); t = sum(x[2] for x in xs)
    w = fit(xs, nk, s == "reduce")
    add = lambda x: sum(wi * xi for wi, xi in zip(w, x[3]))
    for i, k in enumerate(STAGE[s]):
        out[NAMES[k]] = w[i] * 1e9
    print(f"## {s}: 回 {len(xs)}、CPU {c:.2f} 秒・手間 {t:.2f} 秒 (比 {c / max(t, 1e-9):.2f})")
    print("   重み (ns / 1 単位): " + "・".join(f"{NAMES[k]} {w[i] * 1e9:.4g}" for i, k in enumerate(STAGE[s])))
    big = [x for x in xs if x[1] >= 0.05]
    rat = [x[1] / (x[2] + add(x)) for x in big if x[2] + add(x) > 0]
    tt = t + sum(add(x) for x in xs)
    if rat:
        print(f"   直した後の比: 全体 {c / tt:.2f}、CPU 0.05 秒以上の {len(rat)} 件で中央値 {statistics.median(rat):.2f}・幾何平均 {statistics.geometric_mean(rat):.2f}・最小 {min(rat):.2f}・最大 {max(rat):.2f}")
    for x in sorted(big, key=lambda x: -x[1])[:10]:
        print(f"     {x[0]}: CPU {x[1]:.2f} 手間 {x[2]:.2f} → {x[2] + add(x):.2f} (比 {x[1] / max(x[2], 1e-9):.2f} → {x[1] / max(x[2] + add(x), 1e-9):.2f})")
print("重み:", " ".join(f"ENOMOTO_T_TICKS_W_PX_{k.upper()}={v:.4g}" for k, v in out.items()))
