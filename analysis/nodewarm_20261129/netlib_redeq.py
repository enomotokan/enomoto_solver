"""11 節の確かめ: LP の前処理の等式の階数判定 (`ENOMOTO_REDEQ_MODE` 0・2 で通る経路。共通化で疎な経路を LU の消去に替えた) で、
Netlib (.netlib_cache の 93 問) の結果が既定 (REDEQ_MODE=1、重複除去だけ) と変わらないかを見る。
python analysis/nodewarm_20261129/netlib_redeq.py 出力.jsonl  (1 スレッド、lp_solver=simplex、上限 120 秒。止めても続きから回る)"""
import json, os, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TL = 120.0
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
        r = json.loads(l); done.add((r["problem"], r["mode"]))
c = REPO / ".netlib_cache"
names = [n for n in (c / "problems.txt").read_text().split() if n]
for n in names:
    for mode in ["1", "0", "2"]:
        if (n, mode) in done:
            continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"ENOMOTO_REDEQ_MODE": mode, "RAYON_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
        try:
            pr = subprocess.run([sys.executable, __file__, "--worker", str(c / "mps" / f"{n}.mps")], env=env, capture_output=True, text=True, timeout=TL + 120)
            res = [json.loads(l[2:]) for l in pr.stdout.splitlines() if l.startswith("@@")]
            r = res[-1] if res else {"status": "crash", "err": pr.stderr[-300:]}
        except subprocess.TimeoutExpired:
            r = {"status": "killed"}
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": n, "mode": mode, **r}) + "\n")
