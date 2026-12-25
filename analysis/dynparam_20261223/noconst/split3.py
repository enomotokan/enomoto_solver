"""b2 の 3 個で気になった所の切り分け: python3 split3.py → res_split3.jsonl (続きから回る)。`python3 split3.py sum` で集計だけ。
腕は既定・3 個・1 個ずつ。選んだ偏りを避けるため、ab3.py で使っていない種 (4〜) で測る。1 本ずつ直列に、腕の順は組ごとにずらす。
見る所: mas76 4T (3 種とも 2〜3 割遅い)、1T の 1 ノードの秒 (roll3000・eil33-2・mc11)、blp-ar98 4T (300 秒で進むノードが 3 種とも少ない)。"""
import json, math, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]; OUT = D / "res_split3.jsonl"
sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
A = {"def": None, "b2": "crow1,kfrac,kmax", "crow1": "crow1", "kfrac": "kfrac", "kmax": "kmax"}; N = list(A)
G = [("mas76", 4, range(4, 14)), ("roll3000", 1, range(4, 7)), ("eil33-2", 1, range(4, 7)), ("mc11", 1, range(4, 7)), ("blp-ar98", 4, range(4, 7))]
R = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
if sys.argv[1:] != ["sum"]:
    done = {(r["p"], r["t"], r["s"], r["a"]) for r in R}
    env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(W / "python")}
    for p, t, S in G:
        for s in S:
            for a in N[s % 5:] + N[:s % 5]:
                if (p, t, s, a) in done: continue
                env = env0 | {"ENOMOTO_MIP_THREADS": str(t), "ENOMOTO_T_MIP_SEED": str(s)} | ({"ENOMOTO_MIP_NOCONST": A[a]} if A[a] else {})
                q = subprocess.run([sys.executable, str(W / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, W / ".miplib_cache")), "--time-limit", "300", "--threads", str(t)], env=env, capture_output=True, text=True, cwd="/")
                r = json.loads(q.stdout.strip().splitlines()[-1]); r = {"p": p, "t": t, "s": s, "a": a, **{k: r.get(k) for k in ("status", "nodes", "time", "objective", "bound")}}; R.append(r)
                with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
                print(p, t, s, a, r["status"], r["nodes"], round(r["time"], 1), flush=True)
T = {(r["p"], r["t"], r["s"], r["a"]): r for r in R}
for p, t, S in G:
    print(f"{p} {t}T: 腕 比(秒) 1 ノードの秒の比 | 種ごとの 秒/ノード数/下界")
    for a in N:
        K = [s for s in S if (p, t, s, a) in T and (p, t, s, "def") in T]
        if not K: continue
        g = lambda f: math.exp(sum(math.log(f(T[p, t, s, a]) / f(T[p, t, s, "def"])) for s in K) / len(K))
        print("  %-6s %.3f %.3f |" % (a, g(lambda r: r["time"]), g(lambda r: r["time"] / max(1, r["nodes"]))), " ".join("%.0f/%d/%.6g" % (T[p, t, s, a]["time"], T[p, t, s, a]["nodes"], T[p, t, s, a]["bound"]) for s in K))
