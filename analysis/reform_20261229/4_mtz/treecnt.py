"""木での数え (README の 3.4) を詳しい表示から拾う: python treecnt.py 並列 上限秒 スレッド 出力.jsonl 種,種 腕,腕 問題 ...  (秒は並列と表示つきなので比べに使わない)"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
R = os.path.dirname(os.path.abspath(__file__)) + "/../../.."; SRC = os.environ.get("MTZ_SRC", "/home/user/es_mtz4")
par, tl, th, out, seeds, arms = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5].split(","), sys.argv[6].split(",")
def one(t):
    p, s, a = t; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=SRC + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_LOG="1")
    if a != "def": env["ENOMOTO_MIP_MTZ"] = a  # 既定が s になったので、元の腕も 0 を明示する (def は札なし)
    o = subprocess.run([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", f"{R}/.miplib_cache/{p}.mps", tl, th, "1e-4"], env=env, capture_output=True, text=True)
    L = [l for l in o.stdout.splitlines() if l.startswith("{")]
    r = dict(p=p, seed=int(s), th=int(th), arm=a, det=re.findall(r"MIP: MTZ \(.*", o.stderr)[:3], all=re.findall(r"MIP: MTZ all.*", o.stderr), tree=re.findall(r"MIP: MTZ tree.*", o.stderr), front=re.findall(r"MIP: MTZ front.*", o.stderr), **(json.loads(L[-1]) if L else dict(status="crash", err=o.stderr[-300:])))
    open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, [(p, s, a) for p in sys.argv[7:] for s in seeds for a in arms]))
