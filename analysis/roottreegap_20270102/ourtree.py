"""C の当方の側: 最適値を打ち切り値で渡し、1T で木の節と全体の下界を記す。python3 ourtree.py <dump|tree> <出力の所> [問題 ...]。4 本並べ。
dump: 木に入った直後の問題を書き出して止める (ENOMOTO_MIP_DIAG_RECUTDUMP)。tree: 既定の木を 5000 節か 300 秒まで (ENOMOTO_MIP_TCTRACE)。"""
import gzip, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from common import *
mode, S = sys.argv[1], Path(sys.argv[2]); S.mkdir(exist_ok=True, parents=True); P = sys.argv[3:] or B + C; TL = 600 if mode == "dump" else 300
MAXP = set() # 22 問とも最小化
def one(p):
    if mode == "dump" and (S / f"{p}_t0_info.json").exists(): return
    o = OPT[p]; E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_REL_GAP": "1e-4", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_CUTOFF": repr(o + 1e-6 * max(1, abs(o))), "ENOMOTO_MIP_CUTOFF_USER_TREE": "1"}
    E |= {"ENOMOTO_MIP_DIAG_RECUTDUMP": str(S / p), "ENOMOTO_T_MIP_DIAG_RECUTDUMP_AT": "0"} if mode == "dump" else {"ENOMOTO_MIP_TCTRACE": "1", "ENOMOTO_MIP_NODE_LIMIT": "5000"}
    t = time.time(); pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"], env=E, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/"); k = threading.Timer(TL + 100, pr.kill); k.start(); w = res = None; L = []
    for l in pr.stdout:
        L.append(l) if l.startswith(("MIP:", "TCTRACE", "TRSTAT", "{")) else None
        if l.startswith("{"): res = json.loads(l)
        if "RECUTDUMP: wrote" in l: w = l.strip()[-200:]; pr.kill(); break
    pr.wait(); k.cancel()
    gzip.open(D / f"logs/{mode}1_{p}.log.gz", "wt").writelines(L); r = dict(problem=p, mode=mode, t=round(time.time() - t, 1), wrote=w, result=res); open(D / "ourtree.jsonl", "a").write(json.dumps(r) + "\n"); print(short(p), mode, r["t"], w and w[:60], res and (res["status"], res["bound"], res["nodes"]), flush=True)
with ThreadPoolExecutor(4) as ex: list(ex.map(one, P))
