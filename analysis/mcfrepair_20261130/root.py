"""MCF_REPAIR の根だけの比べ: SEED=種 python root.py [札 ...]。
lotsize・neos-3627168-kasai を 1 スレッド・NODE_LIMIT=1・再スタートなし・種 (環境変数 SEED、既定 1) で解く (analysis/fracstart_20261130/root.py の写し)。
ENOMOTO_MIP_DEBUG_MCF をつけ、ログを logs_root/<問題>_<札>_s<種>.log に残す (既にあれば回さない)。1 本ずつ回す。"""
import os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = D.parents[1]
PROBS = ["lotsize", "neos-3627168-kasai"]
DIAG = {"ENOMOTO_MIP_NODE_LIMIT": "1", "ENOMOTO_MIP_DEBUG_MCF": "1", "ENOMOTO_MIP_NO_RESTART": "1"}
VARS = {"def": {}, "a": {"ENOMOTO_MIP_MCF_REPAIR": "a"}}
def one(p, tag):
    seed = os.environ.get("SEED", "1")
    log = D / "logs_root" / f"{p}_{tag}_s{seed}.log"
    if log.exists() and "@@RESULT" in log.read_text():
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(DIAG); env.update(VARS[tag]); env["ENOMOTO_T_MIP_SEED"] = seed
    subprocess.run([sys.executable, str(R / "analysis/smallprob_overhead_20261028/prof_run.py"), "ours", str(R / ".miplib_cache" / f"{p}.mps"), str(log),
                    "--threads", "1", "--time-limit", "900"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(seed, tag, p, log.read_text().splitlines()[-1][:200], flush=True)
if __name__ == "__main__":
    (D / "logs_root").mkdir(exist_ok=True)
    for t in sys.argv[1:] or list(VARS):
        for p in PROBS:
            one(p, t)
