"""roll3000 1T の遅れの切り分け: python3 roll.py → res_roll.jsonl (続きから回る)。`python3 roll.py sum` で集計だけ。
腕: off (前の形)・b1 (既定の 7 個)・7 個を 1 つずつ。秒を比べるので 1 本ずつ直列に、腕の順は種ごとにずらす。"""
import json, math, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; OUT = D / "res_roll.jsonl"
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
B1 = ["ft", "nit", "topk", "pf1", "flip", "g5", "bgmin"]; A = ["off", "b1"] + B1; S = range(3, 11)
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if sys.argv[1:] != ["sum"]:
    mps = str(rb.fetch("roll3000", W / ".miplib_cache")); done = {(r["s"], r["a"]) for r in R}
    env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python"), "ENOMOTO_MIP_THREADS": "1"}
    for s in S:
        for a in A[s % len(A):] + A[:s % len(A)]:
            if (s, a) in done: continue
            env = env0 | {"ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_NOCONST": {"off": "0", "b1": "0,b1"}.get(a, "0," + a)}
            o = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", mps, "--time-limit", "300", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/").stdout
            r = json.loads(o.strip().splitlines()[-1]); r = {"s": s, "a": a, **{k: r[k] for k in ("status", "nodes", "time", "objective", "bound")}}; R.append(r)
            with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
            print(s, a, r["status"], r["nodes"], round(r["time"], 1), flush=True)
T = {(r["s"], r["a"]): r for r in R}
print("腕    比(秒)  1 ノードの秒の比  同じ道筋  種ごとの秒 (ノード数)")
for a in A:
    K = [s for s in S if (s, a) in T and (s, "off") in T]
    if not K: continue
    g = lambda f: math.exp(sum(math.log(f(T[s, a]) / f(T[s, "off"])) for s in K) / len(K))
    print("%-6s %.3f %.3f %d/%d " % (a, g(lambda r: r["time"]), g(lambda r: r["time"] / r["nodes"]), sum(T[s, a]["nodes"] == T[s, "off"]["nodes"] for s in K), len(K)), " ".join("%.0f(%d)" % (T[s, a]["time"], T[s, a]["nodes"]) for s in K))
