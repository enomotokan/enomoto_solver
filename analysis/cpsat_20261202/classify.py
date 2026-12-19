"""問題の型分け: python classify.py → kinds.json (問題ごとの列・行の数と型)。
型 (列の種類だけで決める。閾値なし):
- bin: 全列が 0-1 (純粋な 0-1)
- int: 連続列なし、0-1 でない整数列あり
- mixed: 連続列あり
副の印 (割合をそのまま残す。型の決定には使わない):
- sppc: 行のうち、全係数が 1 で 0-1 列だけの行 (集合の分割・詰め込み・被覆、割り当ての形) の割合
- card: 行のうち、0-1 列だけで係数が全部同じ大きさの行の割合 (sppc を含む)
対象: analysis/combo2_20261125/s2/problems.json の 240 問と P の 58 問 (analysis/bighighs_20261201/c/pw/plan.py の PROBS)。"""
import json, sys
from pathlib import Path
import numpy as np, highspy
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402


def probs():
    a = json.loads((WT / "analysis/combo2_20261125/s2/problems.json").read_text())["all"]
    p = [r for r in json.loads((WT / "analysis/bighighs_20261201/c/pw/solu.json").read_text())]
    return a, sorted(set(p))


def kind(mps):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(mps))
    lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    integ = np.array([int(t) for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, int)
    cl, cu = np.asarray(lp.col_lower_), np.asarray(lp.col_upper_)
    isint = integ != 0
    isbin = isint & (cl >= 0) & (cu <= 1)
    nb, ni, nc = int(isbin.sum()), int((isint & ~isbin).sum()), int((~isint).sum())
    k = "bin" if nb == n else ("int" if nc == 0 else "mixed")
    # 行ごとの係数 (列優先から行へ)
    A = lp.a_matrix_
    st, ix, va = np.asarray(A.start_), np.asarray(A.index_), np.asarray(A.value_)
    col = np.repeat(np.arange(n), np.diff(st))
    allbin = np.ones(m, bool); allone = np.ones(m, bool)
    vmax = np.zeros(m); vmin = np.full(m, np.inf)
    np.logical_and.at(allbin, ix, isbin[col])
    np.logical_and.at(allone, ix, va == 1.0)
    np.maximum.at(vmax, ix, np.abs(va)); np.minimum.at(vmin, ix, np.abs(va))
    cnt = np.bincount(ix, minlength=m)
    nz = cnt > 0
    sppc = float((allbin & allone & nz).sum() / max(m, 1))
    card = float((allbin & (vmax == vmin) & nz).sum() / max(m, 1))
    return dict(kind=k, n=n, m=m, nbin=nb, nint=ni, ncont=nc, nnz=int(len(va)), sppc=round(sppc, 4), card=round(card, 4))


if __name__ == "__main__":
    a, p = probs()
    out = {}
    for name in sorted(set(a) | set(p)):
        try:
            mps = rb.fetch(name, WT / ".miplib_cache")
            out[name] = kind(mps)
        except Exception as e:  # noqa: BLE001
            out[name] = {"error": str(e)[:200]}
        out[name]["in240"] = name in a; out[name]["inP"] = name in p
        print(name, out[name], flush=True)
    (D / "kinds.json").write_text(json.dumps(out, indent=0, ensure_ascii=False))
