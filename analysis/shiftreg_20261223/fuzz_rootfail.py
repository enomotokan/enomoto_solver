"""試作 ENOMOTO_MIP_ROOTFAIL の下界の正しさの fuzz (2026-12-23)。scripts/mip_fuzz_vs_highs.py の乱数の MIP で、
根の LP を解けなかったものとして扱わせ (ENOMOTO_MIP_ROOTFAIL=bf: `f` が試験用の強制、`b` が LP の経路の双対からの安全な下界)、
返った下界が HiGHS の最適値を超えないこと、暫定解の値が最適値を下回らないこと (最大化は向きを逆に) を確かめる。
    ENOMOTO_MIP_ROOTFAIL=bf python3 analysis/shiftreg_20261223/fuzz_rootfail.py 問題数 [開始の種]
奇数の種は目的の符号を反転して最大化で解く (向きの扱いの確かめ)。3 つ目の引数 big なら scripts/mip_fuzz_bigbound.py の 2 つの型
(上限のない整数列の半分に 9.2e17 の有限の上限) で、HiGHS は上限を無限に戻した問題を解く。"""
import os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
src = (ROOT / "scripts/mip_fuzz_vs_highs.py").read_text()
ns = {"__name__": "fz"}
exec(src.split("N=int(sys.argv[1])")[0], ns)  # gen・highs だけ読む (本体のループは除く)
gen, highs, inf = ns["gen"], ns["highs"], ns["inf"]
from enomoto_solver import Model
assert "f" in os.environ.get("ENOMOTO_MIP_ROOTFAIL", ""), "ENOMOTO_MIP_ROOTFAIL=bf で回す"


# 返った解の値が最適値からこの相対ギャップの中であることも、optimal で返ったときに確かめる (既定 1e-9)
GAP = float(os.environ.get("FUZZ_GAP", "1e-9"))


def ours(lp, maximize, upb=None):
    lo, up, c, it, rows, rlo, rup = lp
    up = upb or up
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    if maximize:
        M.set_objective(sum(-cc * x for cc, x in zip(c, xs)), "maximize")
    else:
        M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=GAP, time_limit=20.0, log=False, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
    return s.status, s.objective, s.best_bound


N = int(sys.argv[1]); start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
big = len(sys.argv) > 3 and sys.argv[3] == "big"
if big:
    sys.path.insert(0, str(ROOT / "scripts"))
    _argv = sys.argv; sys.argv = [_argv[0], "0"]
    import mip_fuzz_bigbound as bb  # noqa: E402
    sys.argv = _argv
    cases = [(s, k) for s in range(start, start + N) for k in ("gen", "rc")]
else:
    cases = [(s, None) for s in range(start, start + N)]
bad = 0; hit = 0; finite = 0; gaps = []; t0 = time.time()
for seed, kind in cases:
    lp, upb = bb.gen(seed, kind) if big else (gen(seed), None)
    hs, ho = highs(lp)
    if hs != "Optimal":
        continue
    mx = seed % 2 == 1
    st, obj, bd = ours(lp, mx, upb)
    # 最小化の向きに直した値 (最大化は -1 倍)
    sg = -1.0 if mx else 1.0
    tol = 1e-6 * (1 + abs(ho))
    b = None if bd is None else sg * bd
    z = None if obj is None else sg * obj
    if st != "optimal":
        hit += 1
        if b is not None and b > -inf:
            finite += 1
            gaps.append(ho - b)
    # ギャップで閉じて optimal と言うときの best_bound は暫定解の値 (`Solver::finish_root_gap` の前からの決まり) なので、その分は許す
    tb = tol + (GAP * max(1.0, abs(z)) if st == "optimal" else 0.0)
    ok = (b is None or b <= ho + tb) and (z is None or z >= ho - tol)
    # optimal と言ったら、値は最適値 + ギャップの中
    ok = ok and (st != "optimal" or z <= ho + tol + GAP * max(1.0, abs(z))) and st != "infeasible"
    if not ok:
        bad += 1
        if bad <= 10:
            print("seed", seed, "max" if mx else "min", "highs", ho, "ours", st, obj, "bound", bd, flush=True)
print("bad", bad, "of", len(cases), "| forced path (not optimal)", hit, "finite bound", finite,
      "| optimum - bound: max %.3g mean %.3g" % (max(gaps), sum(gaps) / len(gaps)) if gaps else "", "| time %.1f" % (time.time() - t0))
