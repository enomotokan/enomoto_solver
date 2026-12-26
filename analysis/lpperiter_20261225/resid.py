"""根の LP の最後の残差 (既定と ENOMOTO_LU_TINY_ROOT=1): python resid.py <問題> ... (1T・種 1、上限の秒 RESID_TL 既定 100、並列 RESID_J 既定 4)。
ENOMOTO_DEBUG_EXT_ITERS の「DUAL_TOL_NOISE: basic residual max」のうち、「MIP: root LP <値>」の直前の行を取る"""
import os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
W = os.path.abspath(__file__).rsplit("/analysis/", 1)[0]
def one(a):
    p, root = a
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_DEBUG_EXT_ITERS="1")
    if root: e["ENOMOTO_LU_TINY_ROOT"] = "1"
    q = subprocess.Popen([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{W}/.miplib_cache/{p}.mps", "--time-limit", os.environ.get("RESID_TL", "100"), "--threads", "1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=e, text=True, errors="replace")
    r = dual = None; on = False
    for l in q.stdout:
        if "MIP: solving the root LP" in l: on = True
        m = re.search(r"basic residual max (\S+),.*\(max \|d\| (\S+),", l)
        if on and m: r, dual = m[1], m[2]
        m = re.match(r"MIP: root LP (-?\d\S+) \((\d+) iters", l)
        if on and m: q.kill(); return p, root, r, dual, m[1], m[2]
    return p, root, r, dual, None, None
with ThreadPoolExecutor(int(os.environ.get("RESID_J", "4"))) as ex:
    for x in ex.map(one, [(p, r) for p in sys.argv[1:] for r in (0, 1)]): print(*x, sep="\t", flush=True)
