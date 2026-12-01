"""LU の試作 A (`ENOMOTO_LU_ELIM_SEARCH=1`、因子は既定とビット一致) を LP で測る (純粋な線形代数の速さ、親の依頼、2026-12-01)。
問題: Kennington 16 問 (.netlib_cache/kenn) と Netlib 93 問 (.netlib_cache/mps)。1 スレッド・lp_solver=simplex・上限 600 秒。
設定 def・A を交互に 2 回ずつ。python lpbench.py 出力.jsonl (止めても続きから回る)"""
import json, os, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TL = 600.0
if len(sys.argv) > 1 and sys.argv[1] == "--worker":
    from enomoto_solver import benchmark_highs as bh
    import time
    model = bh._read_our_model(Path(sys.argv[2]))[0]
    t0 = time.perf_counter()
    out = model.solve(lp_solver="simplex", distinguish_infeasible_unbounded=True, threads=1, time_limit=TL, log=False)
    print("@@" + json.dumps({"time": time.perf_counter() - t0, "status": out["status"], "obj": out.get("objective")}))
    sys.exit(0)
OUT = Path(sys.argv[1])
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l); done.add((r["problem"], r["cfg"], r["rep"]))
kenn = sorted((REPO / ".netlib_cache" / "kenn").glob("*.mps"))
net = [REPO / ".netlib_cache" / "mps" / f"{n}.mps" for n in (REPO / ".netlib_cache" / "problems.txt").read_text().split() if n]
CFG = {"def": {}, "A": {"ENOMOTO_LU_ELIM_SEARCH": "1"}}
for path in kenn + net:
    n = path.stem
    for rep in (1, 2):
        for cfg in (["def", "A"] if rep == 1 else ["A", "def"]):
            if (n, cfg, rep) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"RAYON_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", **CFG[cfg]})
            try:
                pr = subprocess.run([sys.executable, __file__, "--worker", str(path)], env=env, capture_output=True, text=True, timeout=TL + 120)
                res = [json.loads(l[2:]) for l in pr.stdout.splitlines() if l.startswith("@@")]
                r = res[-1] if res else {"status": "crash", "err": pr.stderr[-300:]}
            except subprocess.TimeoutExpired:
                r = {"status": "killed"}
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": n, "set": "kenn" if "kenn" in str(path) else "netlib", "cfg": cfg, "rep": rep, **r}) + "\n")
            print(n, cfg, rep, r.get("status"), r.get("time"), flush=True)
