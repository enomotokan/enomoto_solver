"""目的のプロービングが学ぶ含意の確かめの fuzz (README 28 節)。
python analysis/hybrid_20261202/fuzz28/fuzz_objprobe.py 生成器 問題数 [開始seed] [設定]

- 生成器: scripts/mip_fuzz_<生成器>.py の gen(seed) (clique・mcf・symmetric・fixed_charge・vs_highs)
- 設定: def (既定) / stress (目的のプロービングを回りやすくする) / at_stress (HYBRID=at と stress) / at (HYBRID=at、根で早く暫定解を出す) / combo (elrapgtu + rtc + LCGGAP=s) / combo7 (elrapgtufn + rtc + LCGGAP=su) / compf (COMPSPLIT=1f)
- 1 問ごとに HiGHS で最適解 x* を求めて `ENOMOTO_MIP_DEBUG_SOL` に渡し、1 スレッドで解く。
- 誤答 (最適値・状態の違い) と、含意がデバッグ解を切った知らせ (`MIP_DEBUG_SOL: implication ... is violated`) を数える。
  前処理の後の空間でデバッグ解が実行不能と出た問題 (列の尺度・双対の簡約で写せない) は、知らせを数えない。"""
import importlib.util, json, os, subprocess, sys, tempfile, time
from pathlib import Path

WT = Path(__file__).resolve().parents[3]
# 目的のプロービングを回りやすくする (暫定解があれば毎ラウンド・ギャップによらず・固定が出なくても止めない)。根で早く暫定解を出す
# HYBRID=at と組むと、カットのループの中で打ち切り値つきのプロービングと含意の学習が多く走る
STRESS = {"ENOMOTO_T_MIP_OBJPROBE_GAP": "1e9", "ENOMOTO_T_MIP_OBJPROBE_P_STREAK": "0", "ENOMOTO_T_MIP_OBJPROBE_GIVEUP": "100000"}
CFG = {
    "def": {},
    "stress": dict(STRESS),
    "at_stress": dict(STRESS, ENOMOTO_MIP_HYBRID="at"),
    "at": {"ENOMOTO_MIP_HYBRID": "at"},
    "combo": {"ENOMOTO_MIP_HYBRID": "elrapgtu", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "s"},
    # 40 節: combo7 (副の流れの解の記録) と COMPSPLIT f (成分ごとの FJ2 で先に全体の暫定解)
    "combo7": {"ENOMOTO_MIP_HYBRID": "elrapgtufn", "ENOMOTO_MIP_NODEROLE": "rtc", "ENOMOTO_MIP_LCGGAP": "su"},
    "compf": {"ENOMOTO_MIP_COMPSPLIT": "1f"},
    # globalshare_20261213: 根の合間の役に節点の LCG の探索役 (NODEROLE l) を入れた組 (節点の定義域から回した LCG の節・閉じたの正しさ)
    "nodel": {"ENOMOTO_MIP_HYBRID": "elrapgtu", "ENOMOTO_MIP_NODEROLE": "rtl", "ENOMOTO_MIP_LCGGAP": "s"},
    # globalshare_20261213 9 節: 倉庫を外した後の持ち越し・共有の試作をまとめて入れた組 (FJ に大域的な境界を渡す GSHARE f、LCG2 の根の閉じた、
    # 含意の境界の持ち越し、LCG1 k・LEARN2 r、LCGSHARE b)
    "gshare": {"ENOMOTO_MIP_GSHARE": "sf", "ENOMOTO_MIP_LCG2": "1", "ENOMOTO_MIP_IBCARRY": "1", "ENOMOTO_MIP_LCG1": "k", "ENOMOTO_MIP_LEARN2": "r", "ENOMOTO_MIP_LCGSHARE": "b"},
}


def load(name):
    spec = importlib.util.spec_from_file_location("g", WT / "scripts" / f"mip_fuzz_{name}.py")
    src = (WT / "scripts" / f"mip_fuzz_{name}.py").read_text()
    # 生成器と HiGHS の呼び方だけを使う (台本の本体の繰り返しは走らせない)
    cut = min(i for i in (src.find("\nN = "), src.find("\nN="), src.find("\nif __name__")) if i >= 0)
    mod = type(sys)("g")
    # 生成器の台本は sys.argv を読む (symmetric の SCALE など)。台本の既定で作る
    argv, sys.argv = sys.argv, [str(spec.origin)]
    try:
        exec(compile(src[:cut], str(spec.origin), "exec"), mod.__dict__)
    finally:
        sys.argv = argv
    return mod


WORKER = r'''
import json, os, sys, importlib.util
sys.path.insert(0, "{wt}")
__file__ = "{me}"
exec(open("{me}").read().split("WORKER = ")[0])
g = load("{gen}")
lp = g.gen({seed})
lo, up, c, it, rows, rlo, rup = lp
from enomoto_solver import Model
inf = float("inf")
M = Model(); xs = [M.add_variable(int if it[j] else float, lo[j], up[j]) for j in range(len(lo))]
M.set_objective(sum(cc * x for cc, x in zip(c, xs)))
for r, l, u in zip(rows, rlo, rup):
    e = sum(v * xs[j] for j, v in r)
    if l == u: M.add_constraint(e == l)
    else:
        if l > -inf: M.add_constraint(e >= l)
        if u < inf: M.add_constraint(e <= u)
s = M.solve(mip_rel_gap=1e-9, threads=int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0) or None)
print("RES", json.dumps([s.status, s.objective]))
'''


def highs_x(lp):
    import highspy
    lo, up, c, it, rows, rlo, rup = lp
    inf = float("inf")
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9)
    K = highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j] if lo[j] > -inf else -K, up[j] if up[j] < inf else K); h.changeColCost(j, c[j])
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, l, u in zip(rows, rlo, rup):
        h.addRow(l if l > -inf else -K, u if u < inf else K, len(r), [a for a, _ in r], [b for _, b in r])
    h.run()
    st = h.modelStatusToString(h.getModelStatus())
    x = list(h.getSolution().col_value) if st == "Optimal" else None
    return st, h.getInfo().objective_function_value, x


def main():
    gen, N = sys.argv[1], int(sys.argv[2])
    start = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    cfg = sys.argv[4] if len(sys.argv) > 4 else "at"
    g = load(gen)
    wrong = viol = nomap = 0
    t0 = time.time()
    with tempfile.TemporaryDirectory() as td:
        for seed in range(start, start + N):
            lp = g.gen(seed)
            hs, ho, x = highs_x(lp)
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(CFG[cfg], ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1")
            if x is not None:
                f = Path(td) / "x.txt"
                f.write_text("\n".join(repr(float(v)) for v in x))
                env["ENOMOTO_MIP_DEBUG_SOL"] = str(f)
            code = WORKER.format(wt=WT, me=Path(__file__).resolve(), gen=gen, seed=seed)
            pr = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=600)
            res = [l for l in pr.stdout.splitlines() if l.startswith("RES ")]
            if not res:
                wrong += 1
                print("seed", seed, "crash", pr.stderr[-300:])
                continue
            os_, oo = json.loads(res[0][4:])
            hmap = {"Optimal": "optimal", "Infeasible": "infeasible", "Unbounded": "unbounded"}.get(hs, hs)
            ok = (hmap == os_) and (hmap != "optimal" or abs(ho - oo) <= 1e-6 * (1 + abs(ho)))
            mapped = "MIP_DEBUG_SOL: reduced objective" in pr.stderr and "feasible true" in pr.stderr
            nv = pr.stderr.count("MIP_DEBUG_SOL: implication") if mapped else 0
            nomap += (x is not None and not mapped)
            if not ok:
                wrong += 1
            if nv:
                viol += 1
            if (not ok or nv) and wrong + viol <= 12:
                print("seed", seed, "highs", hs, ho, "ours", os_, oo, "implication violations", nv)
    print(f"{gen} {cfg}: wrong {wrong} of {N}, problems with implications cutting x* {viol}, debug sol not mapped {nomap}, time {time.time() - t0:.1f}")


if __name__ == "__main__":
    main()
