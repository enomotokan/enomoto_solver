"""クリークの延長が上限 (CLQEXT_CAP) に着く問題を数える。前処理だけを回す (DEBUG_STOP_PRESOLVED)、1T・種 1・60 秒、並べ直しは切 (ENOMOTO_MIP_REORDER=0)。
python3 scan.py <出力.jsonl> <並列数> [名前...]。名前が無ければ .miplib_cache の並べ替えでない問題の全部"""
import glob, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
C = "/home/user/enomoto_solver/.miplib_cache"; P = sys.argv[3:] or sorted(os.path.basename(f)[:-4] for f in glob.glob(C + "/*.mps") if "__" not in f)
done = {json.loads(l)["p"] for l in open(sys.argv[1])} if os.path.exists(sys.argv[1]) else set()
def one(p):
    e = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH="/home/user/es_fix_so/tip", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3="/dev/null", ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
    try: r = subprocess.run([sys.executable, "/home/user/es_fix/scripts/run_miplib_benchmark.py", "--worker-ours", f"{C}/{p}.mps", "--time-limit", "60", "--threads", "1"], env=e, capture_output=True, text=True, errors="replace", timeout=150); err = r.stderr; rc = r.returncode
    except subprocess.TimeoutExpired as x: err = (x.stderr or b"").decode(errors="replace"); rc = "timeout"
    with open(sys.argv[1], "a") as f: f.write(json.dumps({"p": p, "rc": rc, "ext": re.findall(r"MIP: clique extension: .*", err), "cov": re.findall(r"MIP: CLQEXT_COVERED: .*", err), "rd": re.findall(r"MIP: ROWDOM: .*", err)}) + "\n")
with ThreadPoolExecutor(int(sys.argv[2])) as x: list(x.map(one, [p for p in P if p not in done]))
