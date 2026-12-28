"""同一ブロックを集約した列生成の下界 (ソルバーの外、測るだけ)。
使い方: OPENBLAS_NUM_THREADS=1 python3 dw.py 問題 [--rank 0] [--tl 600] [--phase1] [--lp] → dw.jsonl に 1 行足す

- 分解は find.jsonl の rank 番目。つなぐ行だけ (つなぐ列なし)。どのブロックにも入らない列は主問題の連続変数 (整数性を捨てるので緩和のまま)。
- 集約: 費用とつなぐ行の係数まで同じと、列・行の対応で確かめたブロックを 1 つの価格付け (K 個) にする。
- 主問題は LP、行ごとに罰金つきの人工変数。罰金は、人工変数が残ったまま列が尽きたら 10 倍 (5 回まで)。
- 価格付けは highspy の MIP (1 スレッド)。下界は双対の下界で作るので、途中で止めても正しい:
  L(π) = Σ_i (π_i の符号に応じて左右辺) + Σ_k K_k・(ブロック k の (c − Aᵀπ)x の最小の下界) + Σ_{主問題の列} min_{境界} (c − Aᵀπ) x
- 安定化: 中心 (最良の下界の双対) へ 0.8 寄せる。列が出なければ寄せを弱める。初めの中心は元の LP 緩和の双対 (下界は LP 緩和の値から始まる)。
- --phase1: 費用を 0、人工変数の費用を 1 にする。下界が正なら DW の緩和が実行不能 = 元の問題も実行不能。
- --lp: 確かめ用。価格付けを LP にする (値が LP 緩和と一致するはず)。
"""
import argparse, json, math, sys, time
import numpy as np
import highspy
import common as C

INF = highspy.kHighsInf
fin = lambda a, s: np.where(np.isfinite(a), a, s * INF)


def lp_model(Q):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1)
    n, m = Q["n"], Q["m"]
    h.addVars(n, fin(Q["lb"], -1), fin(Q["ub"], 1))
    h.changeColsCost(n, np.arange(n, dtype=np.int32), Q["cost"].astype(float))
    o = np.argsort(Q["ri"], kind="stable")
    st = np.searchsorted(Q["ri"][o], np.arange(m)).astype(np.int32)
    h.addRows(m, fin(Q["rl"], -1), fin(Q["ru"], 1), len(o), st, Q["ci"][o].astype(np.int32), Q["va"][o].astype(float))
    return h


def match(Q, B1, B2, link):
    """B2 の列・行を B1 に写す並びがあれば、集約してよいか (費用・境界・整数・係数・つなぐ行の係数が全部同じか)。並びは色の順。"""
    if len(B1["cols"]) != len(B2["cols"]) or len(B1["rows"]) != len(B2["rows"]):
        return False
    for k1, k2 in (("cols", "rows"), ("ccols", "crows")):  # 番号の順・色の順の 2 通りを試す
        a, b = B1[k1], B2[k1]; r1, r2 = B1[k2], B2[k2]
        if not all(np.array_equal(Q[k][a], Q[k][b]) for k in ("cost", "lb", "ub", "isint")):
            continue
        if not all(np.array_equal(Q[k][r1], Q[k][r2]) for k in ("rl", "ru")):
            continue
        p1 = {int(j): t for t, j in enumerate(a)}; p2 = {int(j): t for t, j in enumerate(b)}
        q1 = {int(j): t for t, j in enumerate(r1)}; q2 = {int(j): t for t, j in enumerate(r2)}
        e1 = sorted((q1[int(Q["ri"][e])], p1[int(Q["ci"][e])], Q["va"][e]) for e in B1["nz"])
        e2 = sorted((q2[int(Q["ri"][e])], p2[int(Q["ci"][e])], Q["va"][e]) for e in B2["nz"])
        if e1 == e2 and all(link.get(int(x), []) == link.get(int(y), []) for x, y in zip(a, b)):
            return True
    return False


class Ray(np.ndarray):
    """極方向の列 (凸結合の行に入れない)"""


class DW:
    def __init__(self, p, rank, how, lp, phase1, aggregate=True, seed=0):
        self.t0 = time.time(); self.seed = seed; self.best_pi = None
        self.lp, self.phase1 = lp, phase1
        Q = self.Q = C.load(p)
        # 目的の係数がすべて整数の列にだけあり、g の倍数なら、下界は g の倍数に切り上げられる
        nzc = Q["cost"] != 0
        self.g = 0.0
        if nzc.any() and Q["isint"][nzc].all() and np.allclose(Q["cost"][nzc], np.round(Q["cost"][nzc]), atol=1e-9):
            self.g = float(np.gcd.reduce(np.abs(np.round(Q["cost"][nzc])).astype(np.int64)))
        LR = next(LR for h, LR in C.link_candidates(Q) if h == how)
        self.off = 0.0 if phase1 else Q["offset"]
        if phase1:
            Q["cost"] = np.zeros(Q["n"])
        rb, cb, nb = C.blocks(Q, LR)
        self.lrows = np.nonzero(LR)[0]; self.nL = len(self.lrows)
        lpos = np.full(Q["m"], -1); lpos[self.lrows] = np.arange(self.nL)
        ri, ci, va = Q["ri"], Q["ci"], Q["va"]
        s = np.nonzero(LR[ri])[0]
        import scipy.sparse as sp
        self.A = sp.csc_matrix((va[s], (lpos[ri[s]], ci[s])), shape=(self.nL, Q["n"]))
        link = {}
        for e in s:
            link.setdefault(int(ci[e]), []).append((int(ri[e]), float(va[e])))
        for v in link.values():
            v.sort()
        cc, rc = C.colors(Q, rb, cb, True)
        def split(x):
            o = np.argsort(x, kind="stable"); st = np.searchsorted(x[o], np.arange(nb + 1)); return [o[st[k]:st[k + 1]] for k in range(nb)]
        R, L, E = split(rb), split(cb), split(rb[ri])
        g = C.groups(Q, rb, cb, nb, True)
        self.blocks, byg = [], {}
        for k in range(nb):
            B = dict(rows=R[k], cols=L[k], nz=E[k], K=1)
            B["ccols"] = B["cols"][np.argsort(cc[B["cols"]], kind="stable")]
            B["crows"] = B["rows"][np.argsort(rc[B["rows"]], kind="stable")]
            for B1 in (byg.get(g[k], []) if aggregate else []):
                if match(Q, B1, B, link):
                    B1["K"] += 1; break
            else:
                byg.setdefault(g[k], []).append(B); self.blocks.append(B)
        self.nb, self.mcols = nb, np.nonzero(cb < 0)[0]
        for B in self.blocks:
            self.make_sub(B)
        self.nprice = 0; self.tprice = 0.0; self.tmaster = 0.0; self.tl_hits = 0
        self.t_setup = time.time() - self.t0

    def make_sub(self, B):
        Q = self.Q; c, r = B["cols"], B["rows"]; nv = len(c)
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("random_seed", self.seed)
        h.addVars(nv, fin(Q["lb"][c], -1), fin(Q["ub"][c], 1))
        I = np.nonzero(Q["isint"][c])[0].astype(np.int32)
        B["mip"] = len(I) > 0 and not self.lp
        if B["mip"]:
            h.changeColsIntegrality(len(I), I, np.array([highspy.HighsVarType.kInteger] * len(I)))
        pc = {int(j): t for t, j in enumerate(c)}; pr = {int(i): t for t, i in enumerate(r)}
        e = B["nz"]; rr = np.array([pr[int(i)] for i in Q["ri"][e]]); o = np.argsort(rr, kind="stable")
        st = np.searchsorted(rr[o], np.arange(len(r))).astype(np.int32)
        h.addRows(len(r), fin(Q["rl"][r], -1), fin(Q["ru"][r], 1), len(e), st,
                  np.array([pc[int(j)] for j in Q["ci"][e][o]], np.int32), Q["va"][e][o].astype(float))
        B["h"] = h; B["AB"] = self.A[:, c].tocsc()

    def price(self, B, obj, gap, tl):
        """(最小の下界, 点か None)。非有界なら -inf。"""
        h = B["h"]; nv = len(B["cols"])
        h.setOptionValue("mip_rel_gap", gap); h.setOptionValue("time_limit", h.getRunTime() + max(tl, 0.5))
        h.changeColsCost(nv, np.arange(nv, dtype=np.int32), obj.astype(float))
        t = time.time(); h.run(); self.tprice += time.time() - t; self.nprice += 1
        st = h.getModelStatus(); info = h.getInfo(); MS = highspy.HighsModelStatus
        if st == MS.kInfeasible:
            raise ArithmeticError("block infeasible")
        if st in (MS.kUnbounded, MS.kUnboundedOrInfeasible):
            return -np.inf, self.ray(B, obj)
        if st == MS.kTimeLimit:
            self.tl_hits += 1
        x = np.array(h.getSolution().col_value) if info.primal_solution_status == 2 else None
        if B["mip"]:
            lb = info.mip_dual_bound
            if x is not None:
                I = self.Q["isint"][B["cols"]]; x = np.where(I, np.round(x), x)
        else:
            lb = info.objective_function_value if st == MS.kOptimal else -np.inf
        return (lb if np.isfinite(lb) else -np.inf), x

    def ray(self, B, obj):
        """非有界のブロックの、費用が下がる極方向 (後退錐を [-1, 1] の箱で切った LP の解)。列の型 Ray で返す。"""
        l = B["h"].getLp(); g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1)
        z = lambda v: np.where(np.isfinite(v) & (np.abs(v) < 1e30), 0.0, 1.0)
        l.integrality_ = []; l.col_cost_ = obj.astype(float)
        l.col_lower_ = -z(np.array(l.col_lower_)); l.col_upper_ = z(np.array(l.col_upper_))
        l.row_lower_ = np.where(z(np.array(l.row_lower_)) == 0, 0.0, -INF); l.row_upper_ = np.where(z(np.array(l.row_upper_)) == 0, 0.0, INF)
        g.passModel(l); g.run(); self.nray = getattr(self, "nray", 0) + 1
        if g.getModelStatus() != highspy.HighsModelStatus.kOptimal or g.getInfo().objective_function_value > -1e-9:
            raise ArithmeticError("block unbounded, no ray")
        return np.array(g.getSolution().col_value).view(Ray)

    def run(self, tl):
        Q, t0 = self.Q, self.t0
        nL, nR = self.nL, self.nL + len(self.blocks)
        K = np.array([float(B["K"]) for B in self.blocks])
        rl, ru = np.concatenate([Q["rl"][self.lrows], K]), np.concatenate([Q["ru"][self.lrows], K])
        hist = []; ev = lambda lb: hist.append((round(time.time() - t0, 2), lb + self.off))
        # 元の LP 緩和の双対 (つなぐ行)
        h = lp_model(Q); h.setOptionValue("random_seed", self.seed); h.setOptionValue("time_limit", float(tl)); t = time.time(); h.run()
        t_lp = time.time() - t
        lp_ok = h.getModelStatus() == highspy.HighsModelStatus.kOptimal
        lpval = h.getInfo().objective_function_value if lp_ok else None
        center = np.array(h.getSolution().row_dual)[self.lrows] if lp_ok else np.zeros(nL)
        M = 1.0 if self.phase1 else 10 * max(1.0, np.abs(center).max(initial=0), np.abs(Q["cost"]).max(initial=0))
        if self.phase1:
            center = np.clip(center, -1, 1)
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("random_seed", self.seed)
        E0, F0 = np.zeros(0, np.int32), np.zeros(0)
        h.addRows(nR, fin(rl, -1), fin(ru, 1), 0, E0, E0, F0)
        ii = np.repeat(np.arange(nR), 2).astype(np.int32); sg = np.tile([1.0, -1.0], nR)
        h.addCols(2 * nR, np.full(2 * nR, M), np.zeros(2 * nR), np.full(2 * nR, INF), 2 * nR, np.arange(2 * nR, dtype=np.int32), ii, sg)
        nart = 2 * nR
        mc = self.mcols
        for j in mc:
            a = self.A[:, [j]]
            h.addCol(float(Q["cost"][j]), float(fin(Q["lb"][j], -1)), float(fin(Q["ub"][j], 1)), a.nnz, a.indices.astype(np.int32), a.data)
        Am = self.A[:, mc]
        seen = [set() for _ in self.blocks]; ncol = 0

        def add(k, x):
            nonlocal ncol
            ray = isinstance(x, Ray); x = np.asarray(x)
            key = (b"r" if ray else b"") + np.round(x, 9).tobytes()
            if key in seen[k]:
                return False
            seen[k].add(key); B = self.blocks[k]; a = B["AB"] @ x; nz = np.nonzero(a)[0]
            e = 0 if ray else 1
            h.addCol(float(Q["cost"][B["cols"]] @ x), 0.0, INF, len(nz) + e, np.append(nz, [nL + k] * e).astype(np.int32), np.append(a[nz], [1.0] * e))
            ncol += 1; return True

        def lagr(pi, gap, cur=None):
            """双対 pi での Lagrange の下界。ついでに列を足す。戻り: (下界, 足した数)"""
            pi = pi.copy()
            pi[(pi > 0) & ~np.isfinite(rl[:nL])] = 0; pi[(pi < 0) & ~np.isfinite(ru[:nL])] = 0
            pi[np.abs(pi) < 1e-11] = 0
            L = float((pi[pi > 0] * rl[:nL][pi > 0]).sum() + (pi[pi < 0] * ru[:nL][pi < 0]).sum())
            if len(mc):
                rc = Q["cost"][mc] - Am.T @ pi; rc[np.abs(rc) < 1e-9 * (1 + np.abs(Q["cost"][mc]))] = 0
                L += float((rc[rc > 0] * Q["lb"][mc][rc > 0]).sum() + (rc[rc < 0] * Q["ub"][mc][rc < 0]).sum())
            na = 0
            for k, B in enumerate(self.blocks):
                left = tl - (time.time() - t0)
                if left <= 0:
                    return -np.inf, na
                o = Q["cost"][B["cols"]] - B["AB"].T @ pi
                lb, x = self.price(B, o, gap, min(left, 60.0))
                L += B["K"] * lb
                if x is not None:
                    if cur is None:
                        na += add(k, x)
                    else:
                        w1 = np.asarray(x)
                        z = float(Q["cost"][B["cols"]] @ w1 - (B["AB"] @ w1) @ cur[:nL]) - (0.0 if isinstance(x, Ray) else cur[nL + k])
                        if z < -1e-7 * max(1.0, abs(cur[nL + k])):
                            na += add(k, x)
            return L, na

        best, gap, it, raised, status, z, art = -np.inf, 5e-3, 0, 0, "time", np.inf, None
        best, _ = lagr(center, gap)
        if np.isfinite(best):
            self.best_pi = center.copy(); ev(best)
        lagr(np.zeros(nL), gap)
        w = 0.8; miss = 0
        while time.time() - t0 < tl:
            t = time.time(); h.setOptionValue("time_limit", h.getRunTime() + max(1.0, tl - (time.time() - t0))); h.run(); self.tmaster += time.time() - t
            st = h.getModelStatus()
            if st != highspy.HighsModelStatus.kOptimal:
                h.clearSolver(); h.run(); st = h.getModelStatus()
                if st != highspy.HighsModelStatus.kOptimal:
                    status = "master " + h.modelStatusToString(st); break
            z = h.getInfo().objective_function_value; sol = h.getSolution()
            y = np.array(sol.row_dual); art = float(np.array(sol.col_value)[:nart].sum())
            it += 1
            if z - best <= 1e-6 * max(1.0, abs(z)):
                if art > 1e-6 and not self.phase1 and raised < 5:
                    raised += 1; M *= 10; h.changeColsCost(nart, np.arange(nart, dtype=np.int32), np.full(nart, M)); miss = 0; continue
                status = "converged"; break
            a = max(0.0, 1 - (miss + 1) * (1 - w)) if miss else w
            pi = a * center + (1 - a) * y[:nL]
            L, na = lagr(pi, gap, y)
            if L > best + 1e-9 * max(1.0, abs(best)):
                best = L; center = pi; self.best_pi = pi.copy(); ev(best)
            if na:
                miss = 0
            else:
                miss += 1
                if a == 0.0:
                    if gap > 1e-6:
                        gap = 1e-6; miss = 0
                    elif miss > 8:
                        status = "no column"; break
        return dict(status=status, dw=best + self.off, dw_int=(math.ceil((best + self.off) / self.g - 1e-6) * self.g if self.g and self.off == round(self.off) and not self.phase1 and np.isfinite(best) else None),
                    master=z + self.off, art=art, lp=None if lpval is None else lpval + self.off, t_lp=round(t_lp, 2), iters=it, columns=ncol, raised=raised,
                    secs=round(time.time() - t0, 1), prices=self.nprice, t_price=round(self.tprice, 1), t_master=round(self.tmaster, 1), price_tl_hits=self.tl_hits, rays=getattr(self, "nray", 0), hist=hist)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("prob"); ap.add_argument("--rank", type=int, default=0); ap.add_argument("--tl", type=float, default=600)
    ap.add_argument("--phase1", action="store_true"); ap.add_argument("--lp", action="store_true"); ap.add_argument("--noagg", action="store_true"); ap.add_argument("--seed", type=int, default=0); ap.add_argument("--savepi"); ap.add_argument("--out", default="dw.jsonl")
    a = ap.parse_args()
    f = next(r for r in map(json.loads, open(C.HERE / "find.jsonl")) if r["problem"] == a.prob)["best"][a.rank]
    r = dict(problem=a.prob, rank=a.rank, how=f["how"], seed=a.seed, phase1=a.phase1, lp_pricing=a.lp, noagg=a.noagg, tl=a.tl)
    try:
        d = DW(a.prob, a.rank, f["how"], a.lp, a.phase1, not a.noagg, a.seed)
        r.update(nblocks=d.nb, pricing=len(d.blocks), K=sorted((B["K"] for B in d.blocks), reverse=True)[:5], link_rows=d.nL, master_cols=len(d.mcols),
                 blk=[int(np.median([len(B["rows"]) for B in d.blocks])), int(np.median([len(B["cols"]) for B in d.blocks]))], t_setup=round(d.t_setup, 1))
        r.update(d.run(a.tl))
        if a.savepi and d.best_pi is not None:
            np.savez(a.savepi, pi=d.best_pi, rows=d.Q["rowidx"][d.lrows])
    except Exception as e:  # noqa: BLE001
        import traceback
        r.update(status="error", error=repr(e)[:200], tb=traceback.format_exc()[-500:])
    with open(C.HERE / a.out, "a") as h:
        h.write(json.dumps(r, default=float) + "\n")
    print(json.dumps({k: v for k, v in r.items() if k not in ("hist", "tb")}, default=float), flush=True)
    print("  hist", r.get("hist", [])[:3], "...", r.get("hist", [])[-3:], flush=True)


if __name__ == "__main__":
    main()
