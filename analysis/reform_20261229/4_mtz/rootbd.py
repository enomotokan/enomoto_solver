"""根のカットの後の LP の値を腕ごとに比べる: python rootbd.py 並列 上限秒 出力.jsonl 種,種 腕,腕 問題 ...  (腕は ENOMOTO_MIP_MTZ の値、0 は札なし。1T)
値は診断 ENOMOTO_MIP_DEBUG_DUMP_ROOT_X の行の objective (前処理の定数込み)。版は MTZ_SRC (既定 /home/user/es_mtz)"""
import subprocess, sys, json, os, time, re, itertools, tempfile
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); R = D + "/../../.."; C = R + "/.miplib_cache/"; SRC = os.environ.get("MTZ_SRC", "/home/user/es_mtz")
par, tl, out, seeds, arms = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3], sys.argv[4].split(","), sys.argv[5].split(",")
def one(t):
    p, s, a = t; T = tempfile.mkdtemp(dir=C + "rootx"); f = T + "/r"; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=SRC + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_DUMP_ROOT_X=f)
    if a != "def": env["ENOMOTO_MIP_MTZ"] = a  # 既定が s になったので、元の腕も 0 を明示する (def は札なし)
    t0 = time.time(); w = subprocess.Popen([sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", C + p + ".mps", str(tl), "1", "1e-4"], env=env, stdout=open(f + "out", "w"), stderr=open(f + "err", "w")); L = ""
    while w.poll() is None and "root LP solution written" not in L: time.sleep(0.2); L = open(f + "err").read()
    if w.poll() is None: w.kill()
    w.wait(); L = open(f + "err").read(); m = re.search(r"root LP solution written.*objective ([-\d.e+]+), ([\d.]+)s", L); o = open(f + "out").read()
    r = dict(p=p, seed=int(s), arm=a, root=float(m[1]) if m else None, sec=float(m[2]) if m else None, out=None if m else o[:160], det=(re.search(r"MIP: MTZ .*", L) or [None])[0], front=(re.search(r"MIP: MTZ front.*", L) or [None])[0], rounds=len(re.findall(r"MIP: cut round \d+: (?!CUT)", L)), wall=round(time.time() - t0, 1), par=par)
    subprocess.run(["rm", "-rf", T]); open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, [(p, s, a) for p in sys.argv[6:] for s in seeds for a in arms]))
