"""差の出た問題を、当方の書き出した LP (成分に分かれる前の d2 と、対称性の行の後の d3) で確かめ、HiGHS の規則の切り分けを付ける。python3 verify.py 並べる本数 問題,.."""
import json, os, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; WT = "/home/user/es_g5b"; O = D / "verify.jsonl"; L = threading.Lock()
LP = "import highspy,sys,json\nh=highspy.Highs()\nfor k,v in (('output_flag',False),('threads',1),('presolve','off'),('time_limit',150.)): h.setOptionValue(k,v)\nassert h.readModel(sys.argv[1])!=highspy.HighsStatus.kError\nn=h.getNumCol(); m=h.getNumRow()\nif n: h.changeColsIntegrality(n,list(range(n)),[highspy.HighsVarType.kContinuous]*n)\nh.run(); print(json.dumps([h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,m,n]))"
def sh(c, t, **k):
    try: q = subprocess.run(c, capture_output=True, text=True, timeout=t, cwd=D, **k); return json.loads(q.stdout.strip().splitlines()[-1]) if q.stdout.strip() else (q.stderr.strip().splitlines() or ["空"])[-1][:200]
    except subprocess.TimeoutExpired: return "timeout"
def one(p):
    r = {"problem": p}
    with tempfile.TemporaryDirectory(dir="/tmp/claude-0/s/626640800549/scratchpad") as td:
        f = {k: Path(td) / f"{k}.mps" for k in ("d2", "d3")}
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(PYTHONPATH=f"{WT}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=str(f["d2"]), ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(f["d3"]), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
        try: subprocess.run([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", "150", "--threads", "1"], env=e, capture_output=True, timeout=200, cwd="/")
        except subprocess.TimeoutExpired: r["pre_timeout"] = True
        for k in f:
            if f[k].exists() and f[k].stat().st_size: r[k] = sh([sys.executable, "-c", LP, str(f[k])], 220)
    for n, o in (("h", "none"), ("h15_16", "15+16"), ("h15", "15"), ("h16", "16"), ("h12", "12"), ("h9", "9")):
        x = sh([sys.executable, "hlp.py", p, o, "120"], 260); r[n] = x["obj"] if isinstance(x, dict) and x.get("status") in ("Optimal", "reduced") else (x if isinstance(x, str) else x.get("status"))
    with L, open(O, "a") as g: g.write(json.dumps(r) + "\n")
with ThreadPoolExecutor(int(sys.argv[1])) as ex: list(ex.map(one, sys.argv[2].split(",")))
