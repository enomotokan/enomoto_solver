"""根だけの走り (1T・種 1・上限 600 秒・ノード 1 まで)。python3 run_root.py [並べる数]
当方 = 011c92cf53 (作業木 es_uc7)、HiGHS = 1.16.1 に highs_hfix.patch を当てた診断版 (求解の動きは同じ、固定の出どころを数えるだけ)。
打ち切り値 U は、HiGHS (種 0、analysis/gapsplit_20261221) が最初に根で再スタートしたときの暫定解の値。目的値が整数の問題は U − 0.99。
固定の数を見る走りなので、秒は比べない (並べて回す)。"""
import gzip, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = "/home/user/es_uc7"
H = "/tmp/claude-0/s/215476298424/scratchpad/hsrc/HiGHS/build/bin/highs"
U = {"neos-911970": 56.85, "swath3": 401.6033632, "unitcal_7": 19635617.19935, "satellites2-60-fs": -15.99, "nexp-150-20-8-5": 231.01,
     "neos-4413714-turia": 45.43392922, "sct2": -230.9891623, "brazil3": 639.01, "neos-873061": 113.6678159, "k1mushroom": -2688.99}
C = lambda p: {"ENOMOTO_MIP_CUTOFF": repr(U[p]), "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"}
ARMS = {"def": lambda p: {}, "cut": C, "cut_u": lambda p: {**C(p), "ENOMOTO_MIP_FIXMORE": "u"}, "cut_ac": lambda p: {**C(p), "ENOMOTO_MIP_HO4_ACFIX": "d"},
        "cut_rcu": lambda p: {**C(p), "ENOMOTO_MIP_TREE4_RCUNION": "1"}}
HARMS = {"h_s0": (0, "", {}), "h_s1": (1, "", {}), "h_noac": (0, "mip_find_analytic_centre=false\n", {}), "h_nobdd": (0, "", {"HFIX_NOBDD": "1"})}
def go(j):
    p, a = j; out = D / "logs" / f"{a}_{p}.log.gz"
    if out.exists(): return
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e["OPENBLAS_NUM_THREADS"] = "1"; mps = f"{MAIN}/.miplib_cache/{p}.mps"
    if a in HARMS:
        s, opt, x = HARMS[a]; e.update(x); of = D / "logs" / f"{a}_{p}.opt"
        of.write_text(f"mip_rel_gap=0\nmip_max_nodes=1\nlog_dev_level=1\n{opt}")
        cmd = [H, "--time_limit", "600", "--random_seed", str(s), "--threads", "1", "--options_file", str(of), mps]
    else:
        e.update(ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NODE_LIMIT="1", PYTHONPATH=WT + "/python"); e.update(ARMS[a](p))
        cmd = [sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", mps, "--time-limit", "600", "--threads", "1"]
    try: r = subprocess.run(cmd, env=e, capture_output=True, text=True, timeout=1000, cwd="/"); t = r.stdout + "\n" + r.stderr
    except subprocess.TimeoutExpired as x: t = "TIMEOUT\n" + (x.stdout or b"").decode() + (x.stderr or b"").decode()
    with gzip.open(out, "wt") as f: f.write(t)
    if a in HARMS: of.unlink()
    print(a, p, len(t), flush=True)
if __name__ == "__main__":
    J = [(p, a) for p in U for a in [*HARMS, *ARMS]]
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 3) as ex: list(ex.map(go, J))
