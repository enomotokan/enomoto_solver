"""ギャップを指定して「最適」で返るときの best_bound の正しさの fuzz (README 19 節)。
    ENOMOTO_MIP_THREADS=1 python3 analysis/polishroot_20261224/fuzz_gapbound.py 台本 問題数 出力.jsonl [開始の種]
台本は scripts/ の乱数の MIP の名前 (gen・highs を持つもの: mip_fuzz_vs_highs・mip_fuzz_components など)。奇数の種は最大化で解く。
ギャップ 0・1e-4・1e-2・0.1 で解き、(最小化に直して) best_bound が HiGHS の最適値を越えない・mip_gap が指定を越えない・解の値が最適値を下回らないことを見る。
出力の行を版の間で比べれば、道筋 (解の値・ノード) が変わらないことも見られる。"""
import json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
name, N, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
start = int(sys.argv[4]) if len(sys.argv) > 4 else 0
src = (ROOT / f"scripts/{name}.py").read_text()
ns = {"__name__": "fz", "__file__": str(ROOT / f"scripts/{name}.py")}
for cut in ("\nif __name__", "def main():", "\nN=int(sys.argv[1])", "\nN = int(sys.argv[1])"):
    src = src.split(cut)[0]
sys.argv = [name, "0"]
exec(src, ns)
gen, highs, inf = ns["gen"], ns["highs"], float("inf")
from enomoto_solver import Model
T = int(os.environ.get("ENOMOTO_MIP_THREADS", "1"))


def ours(lp, mx, gap):
    lo, up, c, it, rows, rlo, rup = lp
    M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
    sg = -1.0 if mx else 1.0
    M.set_objective(sum(sg * cc * x for cc, x in zip(c, xs)), "maximize" if mx else "minimize")
    for r, l, u in zip(rows, rlo, rup):
        e = sum(v * xs[j] for j, v in r)
        if l == u: M.add_constraint(e == l)
        else:
            if l > -inf: M.add_constraint(e >= l)
            if u < inf: M.add_constraint(e <= u)
    s = M.solve(mip_rel_gap=gap, time_limit=20.0, log=False, threads=T)
    return s.status, None if s.objective is None else sg * s.objective, None if s.best_bound is None else sg * s.best_bound, s.mip_gap, s.nodes, getattr(s, "root_bound", None)


n = 0; bad = {}; below = 0; nst = {}; fin = 0; worse = 0; t0 = time.time()
with open(out, "w") as f:
    for seed in range(start, start + N):
        lp = gen(seed)
        hs, ho = highs(lp)[:2]
        if hs != "Optimal":
            continue
        n += 1
        tol = 1e-6 * (1 + abs(ho))
        if not any(lp[3]):
            continue  # 連続だけの問題は LP の道で、best_bound は None
        for gap in (0.0, 1e-4, 1e-2, 0.1):
            r = ours(lp, seed % 2 == 1, gap)
            st, z, b, g = r[:4]
            f.write(json.dumps([seed, gap, *r]) + "\n")
            why = []
            nst[st] = nst.get(st, 0) + 1
            if st != "optimal":
                # 捨てる札 (ENOMOTO_DEBUG_LEAFDROP) のとき: 最適と言わないのは正しい。下界が最適値を越えない・解の値を越えないことだけを見る
                if not os.environ.get("ENOMOTO_DEBUG_LEAFDROP"): why.append("status")
                worse += z is not None and z > ho + tol  # 前の形 (解の値を下界として返す) なら誤りになる回
                if b is not None and b > -inf:
                    fin += 1
                    if b > ho + tol: why.append("bound")
                    if z is not None and b > z + tol: why.append("bound>z")
            else:
                if b > ho + tol: why.append("bound")
                if z < ho - tol or z > ho + tol + gap * max(1, abs(z)): why.append("value")
                if g > gap * (1 + 1e-6) + 1e-8: why.append("gap")
                below += b < z - 1e-9 * max(1, abs(z))
            for w in why:
                k = (gap, w); bad[k] = bad.get(k, 0) + 1
                if bad[k] <= 3: print(w, "seed", seed, "gap", gap, "highs", ho, "ours", r, flush=True)
print(name, "T", T, "問題", n, "違反", bad, "下界 < 値の回", below, "返り", nst, "最適以外で下界が有限", fin, "最適以外で値が最適値より悪い", worse, "%.0fs" % (time.time() - t0))
