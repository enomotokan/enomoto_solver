"""予測と強分枝の実測 (診断 `g`): python diag_g.py 秒 腕 問題…。solver.rs の強分枝ごとの `BRG` の行から、列 (-2)・行 (-1)・和 (0)・クリーク (1)・D (2) の別に
(1) 実測の伸び ÷ 予測の伸びの比 (合計どうしと中央値、両側を別の観測として、打ち切りまでの隙間で頭打ち)、(2) 予測の点数と実測の点数 (両側の積) の順位相関、
(3) 式で、構成する列の衝突・推論・打ち切りの率の集め方 3 通り (平均・重み付き平均・最大) と実測の順位相関、(4) 退化の重み w が正の割合"""
import os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from measure import CACHE, R, mark
import numpy as np
def rank(a): _, i, c = np.unique(a, return_inverse=True, return_counts=True); return (np.cumsum(c) - (c - 1) / 2)[i]
def rho(a, b): a, b = rank(np.asarray(a)), rank(np.asarray(b)); return float(np.corrcoef(a, b)[0, 1]) if len(a) > 9 and a.std() > 0 and b.std() > 0 else float("nan")
def go(p, arm, tl):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_BRROW": arm, "PYTHONPATH": str(R / "python")}
    with tempfile.TemporaryFile("w+") as f:
        subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(CACHE / f"{p}.mps"), "--time-limit", tl, "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=f, cwd="/"); f.seek(0)
        T = f.readlines(); L = [list(map(float, l.split()[1:])) for l in T if l.startswith("BRG ")]; B = np.array([r for r in (list(map(float, l.split()[1:8])) for l in T if l.startswith("BRC ")) if len(r) >= 7], float)
    A = np.array([r[:32] for r in L if len(r) >= 32], float); out = [f"== {p} {arm} {tl}秒: {len(L)} 本 (形の合わない行 {len(L) - len(A)})"]
    if not len(A): return "\n".join(out)
    node, kind, ln, obs, v, pred, g0, g1, c0, c1, gap, w = A[:, :12].T; pg = A[:, 12:14]
    G = np.where(np.stack([c0, c1], 1) > 0, gap[:, None], np.minimum(np.maximum(np.stack([g0, g1], 1), 0), gap[:, None])); P = np.minimum(pg, gap[:, None]); act = np.maximum(G[:, 0], 1e-6) * np.maximum(G[:, 1], 1e-6)
    out.append(f"  w > 0 の割合 {np.mean(w > 0):.3f} (測った候補ごと)、節ごと {np.mean([w[node == k][0] > 0 for k in np.unique(node)]):.3f}")
    for k, nm in ((-2, "列"), (-1, "行"), (0, "和"), (1, "クリーク"), (2, "D")):
        for o, on in ((obs == 0, "観測なし"), (obs > 0, "観測あり")):
            m = (kind == k) & o
            if m.sum() < 10: continue
            r = (G[m] / np.maximum(P[m], 1e-12)).ravel()
            out.append(f"  {nm} {on} {m.sum()} 本: 実測/予測 合計 {G[m].sum() / max(P[m].sum(), 1e-12):.2f}・中央値 {np.median(r):.2f}、順位相関 予測 {rho(pred[m], act[m]):.2f}、片側が閉じた {np.mean(c0[m] + c1[m] > 0):.3f}")
        m = kind == k
        if k >= -1 and m.sum() >= 30:
            for t, tn in enumerate(("衝突", "推論", "打ち切り")):
                C = A[m][:, 14 + 6 * t:20 + 6 * t]; cl = (c0[m], c1[m])
                s = [[rho(C[:, h * 3 + q], G[m][:, h]) for h in (0, 1)] + [rho(C[:, h * 3 + q], cl[h]) for h in (0, 1)] for q in range(3)]
                out.append(f"    {nm} {tn}: " + "、".join(f"{a} 伸び {x[0]:.2f}/{x[1]:.2f} 閉じ {x[2]:.2f}/{x[3]:.2f}" for a, x in zip(("平均", "重み付き", "最大"), s)))
    if len(B):  # 分けた子の節: [節, 種類, 上, 測った伸び, 実際の伸び, 閉じた, 分けた側の破れ]
        for k, nm in ((-2, "列"), (-1, "行"), (0, "和"), (1, "クリーク"), (2, "D")):
            b = B[B[:, 1] == k]; q = b[np.isfinite(b[:, 3])]
            if len(b): out.append(f"  子 {nm} {len(b)} 節: 測った分 {len(q)}、実際/測った 合計 {q[:, 4].sum() / max(q[:, 3].sum(), 1e-12):.3f}・実際が測った値の 99% 未満 {np.mean(q[:, 4] < q[:, 3] * .99 - 1e-6) if len(q) else float('nan'):.3f}、破れの最大 {b[:, 6].max():.1e}")
    return "\n".join(out)
if __name__ == "__main__":
    mark("diag_g"); tl, arm, ps = sys.argv[1], sys.argv[2], sys.argv[3:]
    with ThreadPoolExecutor(4) as ex:
        for t in ex.map(lambda p: go(p, arm, tl), ps): print(t, flush=True)
