"""C の追加 (G): 重ならない組で覆える割合。python3 cntg.py 並列 → cntg.jsonl。組は長い順 (L) と乱数の順 (R) の貪欲。
row = 今の行だけ (係数のそろった、ちょうど 1 つ・高々 1 つの行)、clq = 行から出るクリークも (裏返し・係数違い。行を外せるのは行全体が「高々・ちょうど 1 つ」のときだけ)"""
import sys, os, json, time, numpy as np
from concurrent.futures import ProcessPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = D + "/../.."
def one(p):
    import highspy
    t = time.time(); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(f"{R}/.miplib_cache/{p}.mps.gz"); h.ensureRowwise(); lp = h.getLp(); a = lp.a_matrix_
    st, ix, v = np.array(a.start_), np.array(a.index_), np.array(a.value_); m, n = lp.num_row_, lp.num_col_
    lo, up, rl, ru = (np.array(z) for z in (lp.col_lower_, lp.col_upper_, lp.row_lower_, lp.row_upper_))
    I = np.array([int(k) == 1 for k in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, bool)
    b = I & (lo == 0) & (up == 1); nb = max(int(b.sum()), 1); row = np.repeat(np.arange(m), np.diff(st)); nz = np.diff(st); bc = lambda w: np.bincount(row, weights=w, minlength=m)
    cand = []  # (長さ, 行, 列, 行ごと外せるか, 今の行か)
    neq = np.zeros(n, int)
    for s, rhs, oth in ((1.0, ru, rl), (-1.0, -rl, -ru)):
        c = s * v; bl = b[ix]
        with np.errstate(all="ignore"): lowc = np.where(bl, np.minimum(c, 0), np.where(c > 0, c * lo[ix], c * up[ix]))
        lowc = np.nan_to_num(lowc, nan=0.0, posinf=np.inf, neginf=-np.inf); mn = bc(lowc); bb = rhs - mn; ok = np.isfinite(bb) & (bb > 1e-4); B = bb[row]
        q = bl & ok[row] & (np.abs(c) > B / 2 + 1e-4 * np.maximum(B, 1)); k = bc(q); same = bc(np.abs(np.abs(c) - B) > 1e-9) == 0
        full = (k == nz) & (k >= 2) & same & ((rl == ru) | (oth <= mn + 1e-9)); now = full & (bc(c < 0) == 0) & (s > 0)
        if s > 0: np.add.at(neq, ix[(full & (rl == ru))[row]], 1)
        cand += [(int(k[i]), i, ix[st[i]:st[i + 1]][q[st[i]:st[i + 1]]], bool(full[i]), bool(now[i])) for i in np.flatnonzero((k >= 2) & ~((rl == ru) & full & (s < 0)))]
    o = dict(p=p, nb=int(b.sum()), m=m, nnz=len(ix), eq2p=int((neq >= 2).sum()), eq1=int((neq >= 1).sum())); rng = np.random.default_rng(20261231)
    for nm, C in (("row", [c for c in cand if c[4]]), ("clq", cand)):
        for od in "LR":
            L = sorted(C, key=lambda c: -c[0]) if od == "L" else [C[i] for i in rng.permutation(len(C))]
            used = np.zeros(n, bool); g = r = z = 0
            for k, i, cs, f, _ in L:
                w = cs[~used[cs]]
                # 行だけの形は行ごと重ならないものだけ。クリークの形は、残った 2 列以上でも組にできる (行は外せない)
                if len(w) < 2 or (nm == "row" and len(w) < k): continue
                used[w] = True; g += 1
                if f and len(w) == k: r += 1; z += nz[i]
            o[nm + od] = [g, round(float(used.sum() / nb), 3), round(r / max(m, 1), 3), round(float(z / max(len(ix), 1)), 3)]
    o["t"] = round(time.time() - t, 1); return o
def safe(p):
    try: r = one(p)
    except Exception as e: r = dict(p=p, err=repr(e)[:150])
    open(D + "/cntg.jsonl", "a").write(json.dumps(r) + "\n")
if __name__ == "__main__":
    L = [json.loads(l)["p"] for l in open(D + "/cntc.jsonl")]; have = {json.loads(l)["p"] for l in open(D + "/cntg.jsonl")} if os.path.exists(D + "/cntg.jsonl") else set()
    L = sorted((p for p in L if p not in have), key=lambda p: os.path.getsize(f"{R}/.miplib_cache/{p}.mps.gz"))
    with ProcessPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(safe, L))
