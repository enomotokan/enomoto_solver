"""クリーク行の拡張 (extend_clique_rows) の前後比べ: 根の前で止めて (ENOMOTO_MIP_DEBUG_PRETIME=stop)、ログの
'MIP: clique extension: ...' の行 (拡張した行・足した非零・除いた行・辺の数・秒) と PRETIME の行を取る。1T・種 1。
    python3 clqext_ab.py <出力 jsonl> <問題,...> <回数> <base の python> <new の python>
外側の前処理の終わりで止める presolve_ab.py では、拡張はその後に動くので測れない。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
OUT, PROBS, REPS, B, N = Path(sys.argv[1]), sys.argv[2].split(","), int(sys.argv[3]), sys.argv[4], sys.argv[5]
CACHE = Path("/home/user/es_coll/.miplib_cache")
done = {(r["problem"], r["rep"], r["arm"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
for p in PROBS:
    for rep in range(REPS):
        for arm in ("BN" if rep % 2 == 0 else "NB"):
            if (p, rep, arm) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(PYTHONPATH=B if arm == "B" else N, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="stop")
            t0 = time.time()
            r = subprocess.run([sys.executable, "/home/user/enomoto_solver/scripts/run_miplib_benchmark.py", "--worker-ours", str(CACHE / f"{p}.mps"), "--time-limit", "600", "--threads", "1"],
                               cwd="/", env=env, capture_output=True, text=True, errors="replace")
            ce = [l for l in r.stderr.splitlines() if l.startswith("MIP: clique extension:")]
            pt = [l for l in r.stderr.splitlines() if l.startswith("PRETIME total")]
            m = re.search(r"clqext=([0-9.]+)", pt[0]) if pt else None
            rec = {"problem": p, "rep": rep, "arm": arm, "clqext": float(m.group(1)) if m else None, "ext": [re.sub(r"[0-9.]+s\)", "s)", l) for l in ce],
                   "ext_raw": ce, "wall": round(time.time() - t0, 2)}
            with open(OUT, "a") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(p, rep, arm, rec["clqext"], len(ce), flush=True)
