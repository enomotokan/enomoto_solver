"""試作 ENOMOTO_MIP_PATH_FRACSTART の根だけの比べ: python root.py 並べる数 [札 ...]。
5 問 × 札を 1 スレッド・NODE_LIMIT=1・再スタートなし・種 (環境変数 SEED、既定 1) で解く (analysis/aggrsel_20261121/ours_root.py の写し)。
ENOMOTO_MIP_SEPSTAT (分離器ごとの寄与) と ENOMOTO_MIP_PATH_FRACSTART_LOG をつけ、ログを logs/<問題>_<札>.log に残す (既にあれば回さない)。"""
import os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent
R = D.parents[1]
PROBS = ["mc11", "p200x1188c", "beasleyC3", "neos-911970", "unitcal_7"]
DIAG = {"ENOMOTO_MIP_NODE_LIMIT": "1", "ENOMOTO_MIP_SEPSTAT": "1", "ENOMOTO_MIP_PATH_FRACSTART_LOG": "1", "ENOMOTO_MIP_NO_RESTART": "1"}
VARS = {"def": {}, "fa": {"ENOMOTO_MIP_PATH_FRACSTART": "a"}, "fb": {"ENOMOTO_MIP_PATH_FRACSTART": "b"}}
def one(job):
    p, tag = job
    seed = os.environ.get("SEED", "1")
    log = D / "logs" / (f"{p}_{tag}.log" if seed == "1" else f"{p}_{tag}_s{seed}.log")
    if log.exists() and "@@RESULT" in log.read_text():
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(DIAG); env.update(VARS[tag]); env["ENOMOTO_T_MIP_SEED"] = seed
    subprocess.run([sys.executable, str(R / "analysis/smallprob_overhead_20261028/prof_run.py"), "ours", str(R / ".miplib_cache" / f"{p}.mps"), str(log),
                    "--threads", "1", "--time-limit", "900"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(tag, p, log.read_text().splitlines()[-1][:200], flush=True)
if __name__ == "__main__":
    nj = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    tags = sys.argv[2:] or list(VARS)
    (D / "logs").mkdir(exist_ok=True)
    with ThreadPoolExecutor(nj) as ex:
        list(ex.map(one, [(p, t) for t in tags for p in PROBS]))
