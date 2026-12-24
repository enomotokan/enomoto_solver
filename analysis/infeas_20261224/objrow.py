"""実際の問題に「目的 <= 値」の行を足して、実行可能・実行不能の境目を作る (CUTINF・INFCHK_NOHEUR の検査用)。
    python3 objrow.py 問題=最適値:刻み,... [種の数=2] [秒=30]
- 行 目的 <= 最適値 の問題は実行可能なので、「実行不能」と答えたら誤り。目的 <= 最適値 - 刻み は実行不能 (刻みは目的の値の格子)。
- 目的を 0 にした形と、元の目的のままの形の両方。環境変数で札を渡す。1 回ごとに 1 行、最後に誤りの数を出す。"""
import os, subprocess, sys, tempfile
from pathlib import Path
import highspy
R = Path(__file__).resolve().parents[2]
SP = [(a, float(b.split(":")[0]), float(b.split(":")[1])) for a, b in (s.split("=") for s in sys.argv[1].split(","))]
NS = int(sys.argv[2]) if len(sys.argv) > 2 else 2
TL = sys.argv[3] if len(sys.argv) > 3 else "30"
import json
bad = n = 0
with tempfile.TemporaryDirectory() as td:
    for p, opt, step in SP:
        for rhs, want in ((opt, "feas"), (opt - step, "infeas")):
            for zero in (0, 1):
                h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(R / f".miplib_cache/{p}.mps"))
                lp = h.getLp(); c = [(j, v) for j, v in enumerate(lp.col_cost_) if v]
                h.addRow(-highspy.kHighsInf, rhs - lp.offset_ + 1e-9 * abs(rhs), len(c), [j for j, _ in c], [v for _, v in c])
                if zero:
                    for j, _ in c: h.changeColCost(j, 0.0)
                f = f"{td}/{p}_{want}_{zero}.mps"; h.writeModel(f)
                for s in range(1, NS + 1):
                    env = dict(os.environ, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(s), OPENBLAS_NUM_THREADS="1")
                    th = env.get("ENOMOTO_MIP_THREADS", "1")
                    pr = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", f, "--time-limit", TL, "--threads", th], env=env, capture_output=True, text=True, errors="replace", cwd="/")
                    r = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
                    st = r["status"]; wrong = want == "feas" and st not in ("optimal", "time_limit") or want == "infeas" and st not in ("infeasible", "time_limit")
                    bad += wrong; n += 1
                    print("WRONG" if wrong else "ok", p, want, "zero" if zero else "obj", f"s{s}", st, r.get("objective"), f"{r.get('time') or 0:.2f}s nodes {r.get('nodes')} CUTINF proved {pr.stderr.count('; proved, root')} not {pr.stderr.count('not proved (margin')} INFCHK {pr.stderr.count('INFCHK:')}", flush=True)
print(f"誤り {bad} / {n}")
