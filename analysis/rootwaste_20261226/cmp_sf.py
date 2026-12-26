"""強分枝の子の LP で分解したての LU を使い回す直し (SB_FRESH_LU) の確かめ (cmp.py の写し): python3 cmp_sf.py → res_cmp_sf.jsonl (続きから)。
同じ作業木で、`ENOMOTO_MIP_SB_FRESH_LU=0` (前の形) と既定 (使い回す) で、下の問題を 1 スレッド・種 1・上限 200 秒で交互に解き、
状態・ノード数・目的値・秒を残す。道筋が変わらない直しなので、状態・ノード数・目的値は全部同じになるはず。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
sys.path.insert(0, str(MAIN / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = ["air03", "neos8", "exp-1-500-5-5", "qnet1", "mik-250-20-75-4", "markshare_4_0",
     "ns1116954", "binkar10_1", "neos17", "piperout-08", "irp", "bnatt400", "pg", "neos-2978193-inde", "neos-957323",
     "physiciansched6-2", "30n20b8", "n5-3", "neos-1445765", "air05", "mas76", "nursesched-sprint02", "piperout-27", "neos-860300", "neos-3046615-murg"]
ARMS = {"before": {"ENOMOTO_MIP_SB_FRESH_LU": "0"}, "after": {}}
OUT = D / "res_cmp_sf.jsonl"
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat FKBv sbfresh cmp\nstart {time.strftime('%m-%d %H:%M')}\n")
try:
    for i, p in enumerate(P):
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        for arm in (["before", "after"] if i % 2 == 0 else ["after", "before"]):
            if (p, arm) in done: continue
            wt = MAIN
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(wt / "python"), ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", **ARMS[arm])
            out = subprocess.run([sys.executable, str(wt / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "200", "--threads", "1"],
                                 cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            err, out = out.stderr, out.stdout
            sfl = [l for l in err.splitlines() if 'SB_FRESH_LU' in l]
            res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "arm": arm, "status": res["status"], "nodes": res["nodes"], "objective": res["objective"], "time": res["time"], "sf": sfl[-1][:200] if sfl else None}) + "\n")
            print(p, arm, res["status"], res["nodes"], res["objective"], round(res["time"], 1), flush=True)
finally:
    MARK.unlink(missing_ok=True)
