"""DWSCAN 段 1.5: 採った分解 (scan.py、前処理の後の行列) の Dantzig–Wolfe の根の下界を、ソルバーの外で列生成で測る。

使い方 (リポジトリの根で): OPENBLAS_NUM_THREADS=1 python analysis/dwscan_20261211/dw/dwcg.py [--agg] [--tl 秒] 問題 ...
結果は dw/dwcg.jsonl に 1 問 1 行 (--agg なら dwcg_agg.jsonl)。

形:
- 問題は dump.py の書き出し (ENOMOTO の前処理の後、/home/user/dwscan_pre/<問題>.mps.gz、最小化の形と定数項)。
  scan.py の clean で除く固定の列は、その値を行の左右辺と定数項に移す。どの行にも現れない列は、境界の上で費用を最小にする値を定数項に足す。
- 分解は scan.py が採ったもの (同じ条件、同じ種の METIS)。つなぐ行は主問題の行。つなぐ列は主問題の変数として残し、
  それを含むブロックごとに写し (copy) を持たせ、主問題に「元 − 写し = 0」の行を置く (GCG と同じ形)。
  主問題だけの列 (つなぐ行にだけ現れる列) は主問題の連続変数。
- 主問題は LP (highspy、列を足して温めて解き直す)。行ごとに罰金つきの人工変数を置く (最初の実行可能性のため)。
- 価格付けはブロックごとの MIP (highspy、1 スレッド)。ブロックの最小の下界 (MIP の双対の下界) で Lagrange の下界を出す:
  L(π) = Σ_i (π_i > 0 なら π_i·下限、< 0 なら π_i·上限) + Σ_k K_k·v_k(π) + Σ_{主問題の列 j} min_{境界} (c_j − A_jᵀπ) x_j
  (v_k = ブロック k の (c − Aᵀπ) の最小の下界、K_k = 集約したブロックの数。どの π でも元の MIP の下界になる)。
- 双対の安定化: Wentges の平滑化 (α = 0.5、中心は最良の下界を出した π)。列が足せなければ今の双対で価格付けし直す。
- 止める: 主問題の値 (罰金つき) と最良の下界の差が 1e-6 (相対) 以下、または時間 (既定 900 秒)。
- --agg: 同じ形のブロック (指紋が同じで、列・行の並び順で係数・費用・境界・つなぐ行が一致すると確かめたもの) を 1 つの価格付けにまとめ、
  凸性の行を Σλ = K にする (GCG の集約)。
"""
import argparse, json, os, sys, time
from pathlib import Path

import numpy as np
import highspy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import scan as S  # noqa: E402

INF = highspy.kHighsInf


def exact_problem(p):
    """scan.py と同じ分解 (Q の上) と、Q を元の問題と同値にする補正 (固定列・空の列の寄与)。"""
    rec, Q, kept = S.scan(p, "pre", keep=True)
    P = S.read_mps(S.PRE / f"{p}.mps.gz")
    fixed = P["lb"] == P["ub"]
    off = P["offset"] + float((P["cost"][fixed] * P["lb"][fixed]).sum())
    nzf = fixed[P["ci"]]
    shift = np.zeros(P["m"])
    np.add.at(shift, P["ri"][nzf], P["va"][nzf] * P["lb"][P["ci"][nzf]])
    # 行に現れない (固定でない) 列
    inrow = np.zeros(P["n"], bool)
    inrow[P["ci"][~nzf]] = True
    empty = ~fixed & ~inrow
    for j in np.nonzero(empty)[0]:
        c = P["cost"][j]
        if c > 0:
            off += c * P["lb"][j]
        elif c < 0:
            off += c * P["ub"][j]
    # 消えた行 (固定の列だけの行) の実行可能性は問わない (前処理の後なので満たされている)
    Q["rl"] = Q["rl"] - shift[Q["rowidx"]]
    Q["ru"] = Q["ru"] - shift[Q["rowidx"]]
    Q["offset"] = off
    return rec, Q, kept


class Block:
    pass


def build_blocks(Q, kept):
    m, n = Q["m"], Q["n"]
    ri, ci, va = Q["ri"], Q["ci"], Q["va"]
    LR, LC = kept["_LR"], kept["_LC"]
    lab, ub_ = kept["_lab"], kept["_ub"]
    nb = len(ub_)
    inner = ~LR[ri] & ~LC[ci]
    colin = np.zeros(n, bool); colin[ci[inner]] = True
    cblk = np.full(n, -1); cblk[colin] = np.searchsorted(ub_, lab[m + np.nonzero(colin)[0]])
    rblk = np.full(m, -1); rblk[~LR] = np.searchsorted(ub_, lab[np.nonzero(~LR)[0]])
    mastercols = np.nonzero(~colin)[0]  # つなぐ列 + 主問題だけの列
    blocks = []
    order = np.argsort(rblk, kind="stable")
    rows_of = np.split(order, np.searchsorted(rblk[order], np.arange(nb + 1)))[1:nb + 1]
    corder = np.argsort(cblk, kind="stable")
    cols_of = np.split(corder, np.searchsorted(cblk[corder], np.arange(nb + 1)))[1:nb + 1]
    # 非零を行ごとに
    ro = np.argsort(ri, kind="stable")
    rst = np.searchsorted(ri[ro], np.arange(m + 1))
    for k in range(nb):
        B = Block()
        B.k = k
        B.rows = np.sort(rows_of[k])
        B.cols = np.sort(cols_of[k])
        # ブロックの行に現れるつなぐ列 (写し)
        nzr = np.concatenate([ro[rst[i]:rst[i + 1]] for i in B.rows]) if len(B.rows) else np.zeros(0, int)
        lc = np.unique(ci[nzr][LC[ci[nzr]]])
        B.copies = lc
        B.vars = np.concatenate([B.cols, lc])  # 価格付けの変数 (Q の列の番号)
        pos = {int(j): t for t, j in enumerate(B.vars)}
        B.nv = len(B.vars)
        # ブロックの行の行列 (価格付け)
        B.sub_r = np.array([np.searchsorted(B.rows, ri[e]) for e in nzr], dtype=np.int64) if len(nzr) else np.zeros(0, int)
        B.sub_c = np.array([pos[int(ci[e])] for e in nzr], dtype=np.int64) if len(nzr) else np.zeros(0, int)
        B.sub_v = va[nzr]
        B.K = 1
        B.members = [k]
        blocks.append(B)
    return blocks, mastercols, cblk, rblk


def check_identical(Q, kept, blocks, B1, B2, LRmap):
    """B2 が B1 と、列・行の並び順でそのまま一致するか (費用・境界・整数・ブロックの係数・つなぐ行の係数)。"""
    if len(B1.cols) != len(B2.cols) or len(B1.rows) != len(B2.rows) or len(B1.copies) or len(B2.copies):
        return False
    for key in ("cost", "lb", "ub"):
        if not np.array_equal(Q[key][B1.cols], Q[key][B2.cols]):
            return False
    if not np.array_equal(Q["isint"][B1.cols], Q["isint"][B2.cols]):
        return False
    if not (np.array_equal(Q["rl"][B1.rows], Q["rl"][B2.rows]) and np.array_equal(Q["ru"][B1.rows], Q["ru"][B2.rows])):
        return False
    a = sorted(zip(B1.sub_r.tolist(), B1.sub_c.tolist(), B1.sub_v.tolist()))
    b = sorted(zip(B2.sub_r.tolist(), B2.sub_c.tolist(), B2.sub_v.tolist()))
    if a != b:
        return False
    # つなぐ行での係数: 列の位置ごとに (行, 係数) の集合が同じ
    for t in range(len(B1.cols)):
        if LRmap.get(int(B1.cols[t]), []) != LRmap.get(int(B2.cols[t]), []):
            return False
    return True


class DW:
    def __init__(self, p, agg, tl, alpha=0.5, lp=False):
        self.p, self.tl, self.alpha, self.lp = p, tl, alpha, lp
        t0 = time.time()
        self.rec, self.Q, self.kept = exact_problem(p)
        Q = self.Q
        self.blocks, self.mcols, self.cblk, self.rblk = build_blocks(Q, self.kept)
        LR, LC = self.kept["_LR"], self.kept["_LC"]
        self.lrows = np.nonzero(LR)[0]
        lpos = -np.ones(Q["m"], np.int64); lpos[self.lrows] = np.arange(len(self.lrows))
        self.lpos = lpos
        ri, ci, va = Q["ri"], Q["ci"], Q["va"]
        sel = LR[ri]
        # 列ごとのつなぐ行の (主問題の行の番号, 係数)
        co = np.argsort(ci[sel], kind="stable")
        self.lr_c, self.lr_r, self.lr_v = ci[sel][co], lpos[ri[sel]][co], va[sel][co]
        self.lr_st = np.searchsorted(self.lr_c, np.arange(Q["n"] + 1))
        LRmap = {}
        if agg:
            for j in np.unique(self.lr_c):
                s, e = self.lr_st[j], self.lr_st[j + 1]
                LRmap[int(j)] = sorted(zip(self.lr_r[s:e].tolist(), self.lr_v[s:e].tolist()))
        self.agg_groups = 0
        if agg:
            grp = self.kept["_grp"]
            keep, merged = [], 0
            byg = {}
            for B in self.blocks:
                byg.setdefault(int(grp[B.k]), []).append(B)
            for g, L in byg.items():
                reps = []
                for B in L:
                    for R in reps:
                        if check_identical(Q, self.kept, self.blocks, R, B, LRmap):
                            R.K += 1; R.members.append(B.k); merged += 1
                            break
                    else:
                        reps.append(B)
                keep += reps
            self.blocks = sorted(keep, key=lambda B: B.k)
            self.agg_groups = sum(1 for B in self.blocks if B.K > 1)
            self.agg_merged = merged
        self.t_setup = time.time() - t0
        self.box = False
        self.nrays = 0

    # ---------------- 価格付けの MIP
    def make_sub(self, B):
        Q = self.Q
        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        h.setOptionValue("threads", 1)
        h.setOptionValue("mip_rel_gap", 1e-6)
        h.setOptionValue("time_limit", 60.0)
        lb = Q["lb"][B.vars].astype(float); ub = Q["ub"][B.vars].astype(float)
        lb = np.where(np.isfinite(lb), lb, -INF); ub = np.where(np.isfinite(ub), ub, INF)
        h.addVars(B.nv, lb, ub)
        integ = Q["isint"][B.vars] & (not self.lp)
        if integ.any():
            idx = np.nonzero(integ)[0].astype(np.int32)
            h.changeColsIntegrality(len(idx), idx, np.array([highspy.HighsVarType.kInteger] * len(idx)))
        if len(B.rows):
            o = np.argsort(B.sub_r, kind="stable")
            r, c, v = B.sub_r[o], B.sub_c[o], B.sub_v[o]
            st = np.searchsorted(r, np.arange(len(B.rows) + 1)).astype(np.int32)
            rl = Q["rl"][B.rows]; ru = Q["ru"][B.rows]
            rl = np.where(np.isfinite(rl), rl, -INF); ru = np.where(np.isfinite(ru), ru, INF)
            h.addRows(len(B.rows), rl, ru, len(v), st[:-1], c.astype(np.int32), v.astype(float))
        B.h = h
        B.lb, B.ub = lb, ub
        B.hlp = None

    def price(self, B, obj):
        """(c − Aᵀπ) の最小: (下界, 値, 点)。点は None (時間切れで解なし) もある。"""
        h = B.h
        h.changeColsCost(B.nv, np.arange(B.nv, dtype=np.int32), obj.astype(float))
        h.run()
        st = h.getModelStatus()
        info = h.getInfo()
        if st in (highspy.HighsModelStatus.kUnbounded, highspy.HighsModelStatus.kUnboundedOrInfeasible):
            # 非有界: LP 緩和の極方向 (有理の係数なら整数の点の凸包の後退錐 = LP の後退錐) を列にする
            return -np.inf, -np.inf, ("ray", self.ray(B, obj))
        if st == highspy.HighsModelStatus.kInfeasible:
            raise RuntimeError(f"ブロック {B.k} が実行不能")
        x = np.array(h.getSolution().col_value) if info.primal_solution_status == 2 else None
        val = info.objective_function_value if x is not None else np.inf
        integ = self.Q["isint"][B.vars].any() and not self.lp
        if integ:
            lbd = info.mip_dual_bound
        else:
            lbd = val if st == highspy.HighsModelStatus.kOptimal else -np.inf
        if not np.isfinite(lbd):
            lbd = -np.inf
        return min(lbd, val), val, x

    def ray(self, B, obj):
        if B.hlp is None:
            h = highspy.Highs()
            h.setOptionValue("output_flag", False)
            h.setOptionValue("threads", 1)
            h.passModel(B.h.getLp())
            h.changeColsIntegrality(B.nv, np.arange(B.nv, dtype=np.int32), np.array([highspy.HighsVarType.kContinuous] * B.nv))
            h.setOptionValue("presolve", "off")
            B.hlp = h
        h = B.hlp
        h.changeColsCost(B.nv, np.arange(B.nv, dtype=np.int32), obj.astype(float))
        h.run()
        st, has, r = h.getPrimalRay()
        if not has:
            raise RuntimeError(f"ブロック {B.k}: 非有界だが極方向が取れない ({h.modelStatusToString(h.getModelStatus())})")
        r = np.array(r)
        return r / max(1.0, np.abs(r).max())

    # ---------------- 主問題
    def run(self):
        Q = self.Q
        t0 = time.time()
        for B in self.blocks:
            self.make_sub(B)
        nL = len(self.lrows)
        # 主問題の行: つなぐ行 (nL) + 写しの行 + 凸性の行
        copy_rows = []
        for B in self.blocks:
            B.copy_row0 = nL + len(copy_rows)
            for l in B.copies:
                copy_rows.append((B, int(l)))
        nC = len(copy_rows)
        self.conv0 = nL + nC
        for t, B in enumerate(self.blocks):
            B.conv = self.conv0 + t
        nR = nL + nC + len(self.blocks)
        rl = np.concatenate([Q["rl"][self.lrows], np.zeros(nC), [float(B.K) for B in self.blocks]])
        ru = np.concatenate([Q["ru"][self.lrows], np.zeros(nC), [float(B.K) for B in self.blocks]])
        self.rlo, self.rup = rl, ru
        M = 1e4 * (1.0 + float(np.abs(Q["cost"]).max(initial=0.0)))
        self.M = M
        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        h.setOptionValue("threads", 1)
        h.addRows(nR, np.where(np.isfinite(rl), rl, -INF), np.where(np.isfinite(ru), ru, INF), 0, np.zeros(0, np.int32), np.zeros(0, np.int32), np.zeros(0))
        # 人工変数 (行ごとに + と −)
        for i in range(nR):
            h.addCol(M, 0.0, INF, 1, np.array([i], np.int32), np.array([1.0]))
            h.addCol(M, 0.0, INF, 1, np.array([i], np.int32), np.array([-1.0]))
        self.nart = 2 * nR
        # 主問題の列 (つなぐ列 + 主問題だけの列): つなぐ行の係数と、写しの行の +1
        copy_of = {}
        for t, (B, l) in enumerate(copy_rows):
            copy_of.setdefault(l, []).append(nL + t)
        self.mvar0 = h.getNumCol()
        for j in self.mcols:
            s, e = self.lr_st[j], self.lr_st[j + 1]
            idx = list(self.lr_r[s:e]) + copy_of.get(int(j), [])
            val = list(self.lr_v[s:e]) + [1.0] * len(copy_of.get(int(j), []))
            lb, ub = Q["lb"][j], Q["ub"][j]
            h.addCol(float(Q["cost"][j]), lb if np.isfinite(lb) else -INF, ub if np.isfinite(ub) else INF, len(idx),
                     np.array(idx, np.int32), np.array(val, float))
        self.h = h
        # 出発の列: 双対 0 (元の費用) で各ブロックを価格付けした点 (非有界なら極方向)。罰金の大きさの双対から始めると数値が荒れる
        ncols = 0
        for B in self.blocks:
            o = self.sub_obj(B, np.zeros(nR))
            lbd, val, x = self.price(B, o)
            if x is not None:
                self.add_column(B, x)
                ncols += 1

        it = 0
        best_lb = -np.inf
        center = None
        z = np.inf
        mispriced = False
        hist = []
        status = "time"
        while True:
            h.run()
            if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
                # 温めた解き直しが数値で失敗したら、基底を捨てて 1 回だけ解き直す
                h.clearSolver()
                h.run()
            if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
                status = f"master {h.modelStatusToString(h.getModelStatus())}"
                break
            z = h.getInfo().objective_function_value
            y = np.array(h.getSolution().row_dual)
            cur = y
            sep = cur if (center is None or mispriced) else self.alpha * center + (1 - self.alpha) * cur
            # 価格付け
            lag, added, cols = self.lagrange_and_price(sep, cur)
            if lag > best_lb:
                best_lb, center = lag, sep.copy()
            it += 1
            for (B, x) in cols:
                self.add_column(B, x)
            ncols += len(cols)
            mispriced = len(cols) == 0 and sep is not cur
            hist.append((round(time.time() - t0, 2), z, best_lb, len(cols)))
            gap = (z - best_lb) / max(1.0, abs(z))
            if gap <= 1e-6:
                status = "converged"
                break
            if len(cols) == 0 and not mispriced:
                status = "no column"
                break
            if time.time() - t0 > self.tl:
                status = "time"
                break
        sol = np.array(h.getSolution().col_value)
        art = float(sol[:self.nart].sum()) if len(sol) else 0.0
        return dict(status=status, iters=it, columns=ncols, rays=self.nrays, master_z=z + Q["offset"], dw_lb=best_lb + Q["offset"], art=art,
                    secs=round(time.time() - t0, 1), hist=hist[-5:])

    def lagrange_and_price(self, sep, cur):
        Q = self.Q
        nL = len(self.lrows)
        # 行の項
        lo, up = self.rlo, self.rup
        lag = 0.0
        for i in range(self.conv0):
            pi = sep[i]
            if pi > 1e-12:
                lag += pi * lo[i] if np.isfinite(lo[i]) else -np.inf
            elif pi < -1e-12:
                lag += pi * up[i] if np.isfinite(up[i]) else -np.inf
        # 主問題の列の項
        for t, j in enumerate(self.mcols):
            s, e = self.lr_st[j], self.lr_st[j + 1]
            rc = Q["cost"][j] - float((sep[self.lr_r[s:e]] * self.lr_v[s:e]).sum())
            # 写しの行の +1
            rc -= self.copy_dual_sum(j, sep)
            if rc > 1e-12:
                lag += rc * Q["lb"][j] if np.isfinite(Q["lb"][j]) else -np.inf
            elif rc < -1e-12:
                lag += rc * Q["ub"][j] if np.isfinite(Q["ub"][j]) else -np.inf
        cols = []
        for B in self.blocks:
            o_sep = self.sub_obj(B, sep)
            lbd, val, x = self.price(B, o_sep)
            lag += B.K * lbd
            if x is None:
                continue
            o_cur = o_sep if sep is cur else self.sub_obj(B, cur)
            if isinstance(x, tuple):  # 極方向
                r = x[1]
                if float(o_cur @ r) < -1e-9:
                    cols.append((B, x))
                self.nrays += 1
                continue
            # 今の双対での被約費用で、足すかを決める
            rc = float(o_cur @ x) - cur[B.conv]
            if rc < -1e-7 * max(1.0, abs(float(o_cur @ x))):
                cols.append((B, x))
        return lag, None, cols

    def copy_dual_sum(self, j, y):
        s = 0.0
        for B in self.blocks:
            if len(B.copies):
                t = np.searchsorted(B.copies, j)
                if t < len(B.copies) and B.copies[t] == j:
                    s += y[B.copy_row0 + t]
        return s

    def sub_obj(self, B, y):
        Q = self.Q
        o = np.zeros(B.nv)
        nc = len(B.cols)
        o[:nc] = Q["cost"][B.cols]
        for t, j in enumerate(B.cols):
            s, e = self.lr_st[j], self.lr_st[j + 1]
            if e > s:
                o[t] -= float((y[self.lr_r[s:e]] * self.lr_v[s:e]).sum())
        # 写し: 主問題の行 (元 − 写し = 0) で係数 −1 → 被約費用は +y
        for t in range(len(B.copies)):
            o[nc + t] = y[B.copy_row0 + t]
        return o

    def add_column(self, B, x):
        Q = self.Q
        conv = 1.0
        if isinstance(x, tuple):
            x, conv = x[1], 0.0
        nc = len(B.cols)
        xc = x[:nc]
        cost = float(Q["cost"][B.cols] @ xc)
        acc = {}
        for t, j in enumerate(B.cols):
            if xc[t] == 0.0:
                continue
            s, e = self.lr_st[j], self.lr_st[j + 1]
            for r, v in zip(self.lr_r[s:e], self.lr_v[s:e]):
                acc[int(r)] = acc.get(int(r), 0.0) + v * xc[t]
        for t in range(len(B.copies)):
            if x[nc + t] != 0.0:
                acc[B.copy_row0 + t] = -x[nc + t]
        if conv:
            acc[B.conv] = 1.0
        idx = np.array(list(acc.keys()), np.int32)
        val = np.array(list(acc.values()), float)
        self.h.addCol(cost, 0.0, INF, len(idx), idx, val)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("probs", nargs="+")
    ap.add_argument("--agg", action="store_true")
    ap.add_argument("--tl", type=float, default=900.0)
    ap.add_argument("--lp", action="store_true", help="確かめ用: 価格付けを LP 緩和にする (DW の値 = 前処理の後の LP 緩和の値になるはず)")
    a = ap.parse_args()
    out = HERE / (("dwcg_lpcheck" if a.lp else "dwcg_agg" if a.agg else "dwcg") + ".jsonl")
    done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
    for p in a.probs:
        if p in done:
            continue
        try:
            d = DW(p, a.agg, a.tl, lp=a.lp)
            r = d.run()
        except Exception as ex:  # noqa: BLE001
            import traceback
            r = dict(error=repr(ex)[:300], tb=traceback.format_exc()[-800:])
            d = None
        rec = dict(problem=p, agg=a.agg, **(r or {}))
        if d is not None:
            b = d.rec["best"]
            rec.update(decomp=b["how"], nblocks=b["nblocks"], pricing_blocks=len(d.blocks), agg_groups=d.agg_groups,
                       link_rows=int(len(d.lrows)), master_cols=int(len(d.mcols)), t_setup=round(d.t_setup, 1))
        with open(out, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=float) + "\n")
        print(json.dumps({k: v for k, v in rec.items() if k != "hist"}, ensure_ascii=False, default=float), flush=True)


if __name__ == "__main__":
    main()
