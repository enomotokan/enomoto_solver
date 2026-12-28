"""(2) 解くまでの秒: python solve.py <版> <結果.jsonl> [腕...]。直列、1T・120 秒。同じ (問題, 種) の腕は続けて (順は乱数)。済みは飛ばす。
×1 種 1 → q1 種 1 → q2 種 1 → ×1 種 2 → ×1 種 3 の順。×1 種 1 でどの腕も解けなかった問題は、q1 まで"""
import json, os, random, subprocess, sys, tempfile, time
from pathlib import Path
from root import CTL, HIT, M

ver, out, arms = sys.argv[1], Path(sys.argv[2]), sys.argv[3:] or ["0", "s", "a"]
while os.environ.get("SOLVE_WAIT") and not Path(os.environ["SOLVE_WAIT"]).exists():  # 根だけの測定が済むまで待つ
    time.sleep(5)
R = {(r["p"], r["q"], r["s"], r["arm"]): r for r in map(json.loads, out.open())} if out.exists() else {}
D = Path(tempfile.gettempdir()) / "lpcut_q"
D.mkdir(exist_ok=True)
for q, s in (("", 1), ("q1", 1), ("q2", 1), ("", 2), ("", 3)):
    for p in HIT + CTL:
        solved = [R[p, "", 1, a]["status"] == "optimal" for a in arms if (p, "", 1, a) in R]
        if solved and not any(solved) and (q, s) not in (("", 1), ("q1", 1)):
            continue
        f = M / f".miplib_cache/{p}.mps"
        if q:
            g = D / f"{p}_{q}.mps"
            if not g.exists():
                subprocess.run([sys.executable, "-I", str(M / "analysis/frac_20261226/permute_mps.py"), str(f), str(g), q[1:]], check=True)
            f = g
        for a in random.Random(f"{p}{q}{s}").sample(arms, len(arms)):
            if (p, q, s, a) in R:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=ver, ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LPCUT=a)
            cmd = [sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(f), "--time-limit", "120", "--threads", "1"]
            o = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd="/").stdout
            try:
                d = json.loads([l for l in o.splitlines() if l.startswith("{")][-1])
            except (IndexError, ValueError):
                d = dict(status="broken", time=120.0, nodes=0, objective=None, bound=None, root_bound=None)
            r = dict(p=p, q=q, s=s, arm=a) | {k: d.get(k) for k in ("status", "time", "nodes", "objective", "bound", "root_bound")}
            R[p, q, s, a] = r
            with out.open("a") as h:
                h.write(json.dumps(r) + "\n")
print("終わり")
