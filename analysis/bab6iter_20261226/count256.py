"""256 問で、PROPROW の書き換えの符号の数え (SPARSIFY_SIGN=n) と、書き換えの前に消せるクリーク行の数え (ROWDOM_PRE=cn) を取る (道筋は変えない)。
根の LP に入ったら止める。python3 count256.py <作業木> <並列> <出力.jsonl> <秒の上限>。続きから回る。"""
import json, os, re, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
MAIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); W, J, OUT, TL = sys.argv[1], int(sys.argv[2]), sys.argv[3], float(sys.argv[4])
P = open(f"{MAIN}/analysis/errens_20261226/all256.txt").read().split(); done = {json.loads(l)["problem"] for l in open(OUT)} if os.path.exists(OUT) else set(); lk = threading.Lock()
e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_SPARSIFY_SIGN="n", ENOMOTO_MIP_ROWDOM_PRE="cn")
def one(p):
    with tempfile.NamedTemporaryFile("w+", errors="replace") as f:
        t0 = time.time(); w = subprocess.Popen([sys.executable, W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{MAIN}/.miplib_cache/{p}.mps", "--time-limit", "600", "--threads", "1"], stdout=subprocess.DEVNULL, stderr=f, env=e, cwd="/")
        end = "時間切れ"
        while time.time() - t0 < TL:
            t = open(f.name, errors="replace").read()
            if "solving the root LP" in t: end = "根の LP"; break
            if w.poll() is not None: end = f"終わり {w.returncode}"; break
            time.sleep(0.2)
        w.kill(); w.wait(); t = open(f.name, errors="replace").read()
    # サブ MIP の分も混ざるので、主の前処理の段 = PROPROW の行の直前の SPARSIFY_SIGN だけを数える
    ev = re.findall(r"^MIP: SPARSIFY_SIGN n: (\d+) rewrites, (\d+) on inequality rows, (\d+) flip a sign, (\d+) mix the signs, (\d+) rows changed.*\nMIP: PROPROW s: \(a\) rewrote \d+ rows \(nonzeros (\d+) -> (\d+).*?\(([\d.]+)s\)$", t, re.M)
    c = re.findall(r"^MIP: ROWDOM_PRE c: dropped (\d+) covered clique rows of (\d+) \(([\d.]+)s", t, re.M)
    d = dict(problem=p, end=end, secs=round(time.time() - t0, 1), sign=[[float(x) for x in r] for r in ev], pre=[[float(x) for x in r] for r in c])
    with lk: open(OUT, "a").write(json.dumps(d) + "\n"); print(p, end, d["secs"], ev[:1], c[:1], flush=True)
with ThreadPoolExecutor(J) as ex: list(ex.map(one, [p for p in P if p not in done]))
