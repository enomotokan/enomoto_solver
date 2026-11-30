"""why1t 5 節: 試作 TREEEFF の n (rpshgn) を swath3・pg5_34 の種 1〜3 で回す (1 スレッド、600 秒、ログつき)。
版: 先端 + n (es_bg)。比べる既定は同じ版の def (道筋が cd1bf502f と同じかはノード数で確かめる)。
使い方: python run_n.py CFG P S [TL] (c = 11 節の試作 TREEEFF=rpshc) → res_{CFG}.jsonl に 1 行、logs/{P}_{CFG}_s{S}.log.gz"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = Path("/home/user/enomoto_solver")
CFG = {"def": {}, "n": {"ENOMOTO_MIP_TREEEFF": "rpshgn"}, "c": {"ENOMOTO_MIP_TREEEFF": "rpshc"}}
c, p, s = sys.argv[1], sys.argv[2], int(sys.argv[3])
TL = sys.argv[4] if len(sys.argv) > 4 else "600"
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1", **CFG[c]})
t0 = time.time()
pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", TL, "--threads", "1"],
                    cwd=WT, env=env, capture_output=True, text=True, timeout=int(float(TL)) + 300)
res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
result = json.loads(res[-1]) if res else {"status": "crash"}
(D / "logs").mkdir(exist_ok=True)
with gzip.open(D / "logs" / (f"{p}_{c}_s{s}.log.gz" if TL == "600" else f"{p}_{c}_tl{TL}_s{s}.log.gz"), "wt") as f:
    f.write(pr.stderr)
with open(D / (f"res_{c}.jsonl" if TL == "600" else f"res_{c}_tl{TL}.jsonl"), "a") as f:
    f.write(json.dumps({"problem": p, "cfg": c, "seed": s, "wall": round(time.time() - t0, 1), "result": result}) + "\n")
