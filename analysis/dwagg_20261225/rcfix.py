"""DW の双対 π を使ったラグランジュの固定の数え (机上、ソルバーの外)。HEAD5 の依頼 2026-12-26。
使い方: OPENBLAS_NUM_THREADS=1 python3 rcfix.py 問題 --U=U1[,U2...] [--rank 0] [--tl 300] [--npi 5] [--fixtl 300] → rcfix.jsonl に、暫定解 U ごとに 1 行

下界 L(π) のうちブロック k の分 z_k を、x_j を片側に縛ったときの最小値に置き換えても正しい下界のまま。それが「U より良い解の値の上限」T を超えれば x_j は反対側に固定できる。
T は、目的が刻み g の倍数だけなら U − g、そうでなければ U。縛るのは 1 つの写しだけでよく、同じ論が全部の写しに成り立つので、集約したブロック (K 個) では K 倍を数える。
数えるのは 2 値の列だけ。値の境目には 1e-6 × max(1, |T|) の余裕を置く。

- lp: 元の LP 緩和 (前処理の後、カットなし) の被約費用。ブロックに入らない列も数える
- dlp: π を使い、縛ったブロックを LP 緩和で解く (z_k は MIP の下界のまま引く)
- dmip: 同じことを MIP で。「目的 <= z_k + (T − L)」の行を足して、実行不能なら固定、点が 1 つ見つかればやめる。見つかった点は、ほかの列が固定できない証拠に使い回す
π は列生成の途中で下界が上がった時のものから、良い順に npi 個 (値が離れるように間引く)。固定は π ごとに合わせる (和集合)。前の π の固定は次の価格付けに入れない (数えるだけなので)。
"""
import argparse, json, time
import numpy as np
import highspy
import common as C
import dw as D

INF = highspy.kHighsInf
MS = highspy.HighsModelStatus


class Rec(D.DW):
    """下界が上がった π を全部残す"""
    pis = None

    def __setattr__(self, k, v):
        if k == "best_pi" and v is not None:
            self.__dict__.setdefault("pis", []) if self.__dict__.get("pis") is not None else self.__dict__.__setitem__("pis", [])
            self.pis.append(v)
        self.__dict__[k] = v


def bound(d, pi):
    """L(π) (定数項なし) とブロックごとの (目的, z_k, 点)"""
    Q = d.Q; rl, ru = Q["rl"][d.lrows], Q["ru"][d.lrows]; pi = pi.copy()
    pi[(pi > 0) & ~np.isfinite(rl)] = 0; pi[(pi < 0) & ~np.isfinite(ru)] = 0; pi[np.abs(pi) < 1e-11] = 0
    L = float((pi[pi > 0] * rl[pi > 0]).sum() + (pi[pi < 0] * ru[pi < 0]).sum()); mc = d.mcols
    if len(mc):
        rc = Q["cost"][mc] - d.A[:, mc].T @ pi; rc[np.abs(rc) < 1e-9 * (1 + np.abs(Q["cost"][mc]))] = 0
        L += float((rc[rc > 0] * Q["lb"][mc][rc > 0]).sum() + (rc[rc < 0] * Q["ub"][mc][rc < 0]).sum())
    Z = []
    for B in d.blocks:
        o = Q["cost"][B["cols"]] - B["AB"].T @ pi; z, x = d.price(B, o, 1e-6, 60.0); L += B["K"] * z; Z.append((o, z, x))
    return L, Z


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("prob"); ap.add_argument("--U", required=True); ap.add_argument("--rank", type=int, default=0)
    ap.add_argument("--tl", type=float, default=300); ap.add_argument("--npi", type=int, default=5); ap.add_argument("--fixtl", type=float, default=300)
    a = ap.parse_args()
    f = next(r for r in map(json.loads, open(C.HERE / "find.jsonl")) if r["problem"] == a.prob)["best"][a.rank]
    d = Rec(a.prob, a.rank, f["how"], False, False); r = d.run(a.tl); Q = d.Q; off = d.off
    bin_ = Q["isint"] & (Q["lb"] == 0) & (Q["ub"] == 1); nbin = int(bin_.sum())
    print(a.prob, {k: r[k] for k in ("status", "dw", "lp", "secs", "prices", "t_price")}, "2 値", nbin, "刻み", d.g, "ブロック", d.nb, "→", len(d.blocks), flush=True)
    h = D.lp_model(Q); t = time.time(); h.run(); tlp = time.time() - t; rc = np.array(h.getSolution().col_dual); zlp = h.getInfo().objective_function_value
    t = time.time(); P = [(*bound(d, p), i) for i, p in enumerate((d.pis or [])[-40:])]; P.sort(key=lambda x: -x[0]); tb = (time.time() - t) / max(len(P), 1)
    # 良い順に、半分ずつ間引いて npi 個 (一番良いもの、少し前、だいぶ前)
    pick = []; i = 0
    while i < len(P) and len(pick) < a.npi: pick.append(P[i]); i = 2 * i + 1
    for U in map(float, a.U.split(",")):
        T = (U - off) - d.g if d.g else U - off; eps = 1e-6 * max(1.0, abs(T)); T += eps
        base = bin_ & (np.abs(rc) > T - zlp); inb = {}
        o = dict(problem=a.prob, U=U, nbin=nbin, g=d.g, dw=r["dw"], lp=zlp + off, dw_secs=r["secs"], status=r["status"], slack_lp=T - zlp, fix_lp=int(base.sum()), t_lp=round(tlp, 2), pis=[])
        cum = {"dlp": 0, "dmip": 0}; S = {"dlp": [set() for _ in d.blocks], "dmip": [set() for _ in d.blocks]}
        for L, Z, i in pick:
            s = T - L; q = dict(L=L + off, slack=s)
            if s < 0: q["closed"] = True; o["pis"].append(q); continue
            for mode in ("dlp", "dmip"):
                t0 = time.time(); n = cut = 0
                for k, B in enumerate(d.blocks):
                    ob, z, x = Z[k]; c = B["cols"]; nv = len(c); J = np.nonzero(bin_[c])[0]
                    if not np.isfinite(z): continue
                    g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); m = B["h"].getLp()
                    if mode == "dlp": m.integrality_ = []
                    g.passModel(m); g.changeColsCost(nv, np.arange(nv, dtype=np.int32), ob.astype(float))
                    lim = z + s; W = [] if x is None else [np.round(np.asarray(x)[J])]
                    if mode == "dmip":
                        nz = np.nonzero(ob)[0]; g.addRow(-INF, lim, len(nz), nz.astype(np.int32), ob[nz].astype(float)); g.setOptionValue("mip_max_improving_sols", 1)
                    free0 = np.zeros(len(J), bool); free1 = np.zeros(len(J), bool)
                    for w in W: free0 |= w == 0; free1 |= w == 1
                    if mode == "dmip" and not len(nz): free0[:] = free1[:] = True  # 目的が 0 のブロックは固定できない
                    for e, j in enumerate(J):
                        for v in (1, 0):
                            if (free1 if v else free0)[e]: continue
                            if time.time() - t0 > a.fixtl: cut += 1; continue
                            if mode == "dmip" and (int(j), v) in S["dlp"][k]: S["dmip"][k].add((int(j), v)); continue  # LP で済んだものは解かない
                            g.changeColBounds(int(j), float(v), float(v)); n += 1
                            if mode == "dmip": g.setOptionValue("time_limit", g.getRunTime() + 10.0)
                            g.run(); st = g.getModelStatus()
                            if st == MS.kInfeasible or (mode == "dlp" and st == MS.kOptimal and g.getInfo().objective_function_value > lim): S[mode][k].add((int(j), v))
                            elif g.getInfo().primal_solution_status == 2 and mode == "dmip":
                                w = np.round(np.array(g.getSolution().col_value)[J]); free0 |= w == 0; free1 |= w == 1
                            elif mode == "dmip": cut += 1
                            g.changeColBounds(int(j), 0.0, 1.0)
                q[mode] = sum(B["K"] * len(S[mode][k]) for k, B in enumerate(d.blocks)); q["n_" + mode] = n; q["t_" + mode] = round(time.time() - t0, 2); q["cut_" + mode] = cut
            o["pis"].append(q)
        for mode in S:
            # 元の LP の固定との和 (集約した写しは 1 つ目の列しか持たないので、和は写しの数で数えた上限)
            o["fix_" + mode] = sum(B["K"] * len(S[mode][k]) for k, B in enumerate(d.blocks))
            o["new_" + mode] = sum(B["K"] * sum(not base[B["cols"][j]] for j, _ in S[mode][k]) for k, B in enumerate(d.blocks))
        o["t_L"] = round(tb, 2)
        with open(C.HERE / "rcfix.jsonl", "a") as fo: fo.write(json.dumps(o, default=float) + "\n")
        print("  U", U, "T−LP", round(o["slack_lp"], 3), "lp", o["fix_lp"], "dlp", o["fix_dlp"], "(新", o["new_dlp"], ") dmip", o["fix_dmip"], "(新", o["new_dmip"], ")", flush=True)
        for q in o["pis"]: print("    ", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in q.items()}, flush=True)


if __name__ == "__main__": main()
