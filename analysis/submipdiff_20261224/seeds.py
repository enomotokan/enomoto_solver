"""段 2b: 種を変えて Hb と Os を比べる (短い項目だけ)。python3 seeds.py。結果 res2b.jsonl"""
import atexit, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[1]; W = Path(os.environ["SUBMIPDIFF_WORK"]); WT = Path("/home/user/es_x")
MARK = ROOT / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat submipdiff 段 2b\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
R = {(r["item"]): r["cutoff"] for r in map(json.loads, open(D / "res2.jsonl"))}; TL = 30; OUT = D / "res2b.jsonl"
done = {(r["item"], r["arm"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith(("ENOMOTO_", "HIGHS_"))}; env0["OPENBLAS_NUM_THREADS"] = "1"
L = sys.argv[1].split(",") if len(sys.argv) > 1 else None  # 項目を渡せば Os だけを種 1〜4 で
for it in L or [i for i in R if i.startswith("ours/") and not any(x in i for x in ("dano3", "physician", "p200", "860300/2"))]:
    for s in ("1", "2", "3", "4"):
        for a in ("Os",) if L else ("Hb", "Os"):
            if (it, a, s) in done: continue
            mps = str(W / "dump" / f"{it}.mps"); env = dict(env0)
            if a == "Hb":
                o = subprocess.run([str(W / "hsrc/build/bin/highs"), mps, str(TL), s, R[it], "200"], env=dict(env, HIGHS_AS_SUBMIP="1"), capture_output=True, text=True).stdout
                m = re.search(r"^RESULT status (.*) obj (\S+) bound (\S+) nodes (\S+) time (\S+)", o, re.M); r = dict(status=m[1], objective=float(m[2]), nodes=int(m[4]), time=float(m[5])) if m else {"status": "crash"}
            else:
                env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_CUTOFF=R[it], ENOMOTO_MIP_DEBUG_AS_SUBMIP="1", ENOMOTO_MIP_NODE_LIMIT="500")
                o = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", mps, "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True, cwd="/").stdout
                L = [l for l in o.splitlines() if l.startswith("{")]; r = {k: json.loads(L[-1]).get(k) for k in ("status", "objective", "nodes", "time")} if L else {"status": "crash"}
            with open(OUT, "a") as f: f.write(json.dumps({"item": it, "arm": a, "seed": s, "tl": TL, "result": r}) + "\n")
            print(it, a, s, r.get("status"), r.get("objective"), r.get("nodes"), r.get("time"), flush=True)
