"""MIPLIB 2017 の benchmark 240 問を前処理と根だけ (1T・種 1・上限 600 秒・ノード 1 まで) で回し、`ACFIX=d` が 1 本以上固定・締めする問題と、
中心を求める秒を数える。python3 scan240.py scan240.jsonl 作業木 [並べる数 (既定 2)]。続きから回る。
並べて回すので秒は目安 (中心の期限は壁時計なので、時間切れは 1 本ずつより多めに出うる)。取ってきた MPS はディスクのため使い終わりしだい消す。"""
import gzip, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT = Path(sys.argv[1]); WT = sys.argv[2]
sys.path.insert(0, WT + "/scripts"); import run_miplib_benchmark as rb  # noqa: E402
P = [re.sub(r"\.mps(\.gz)?$", "", l.strip()) for l in open(MAIN / "analysis/coll2017_20261219/raw/benchmark-v2.test") if l.strip()]
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
CACHE = MAIN / ".miplib_cache"; (D / "logs_scan").mkdir(exist_ok=True); lk = threading.Lock()
PAT = re.compile(r"ACFIX=d: LP bounds global (\w+), dual (\w+), -L (\S+); fixed (\d+) .*? and (\d+) at .*?tightened (\d+)\+(\d+) \(newly fixed (\d+), .*?work ([\d.]+), ([\d.]+)s\)")
FAIL = re.compile(r"ACFIX=d: the zero-cost IPM failed \(work ([\d.]+), ([\d.]+)s\)")
def go(p):
    if p in done: return
    had = (CACHE / f"{p}.mps").exists()
    try: mps = rb.fetch(p, CACHE)
    except Exception as x: print(p, "取れない", x, flush=True); return
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_HO4_ACFIX="d", PYTHONPATH=WT + "/python")
    try: r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"], env=e, capture_output=True, text=True, timeout=900, cwd="/"); t = r.stdout + "\n" + r.stderr
    except subprocess.TimeoutExpired as x: t = "TIMEOUT\n" + (x.stdout or b"").decode() + (x.stderr or b"").decode()
    with gzip.open(D / f"logs_scan/{p}.log.gz", "wt") as f: f.write(t)
    if not had: mps.unlink(missing_ok=True)
    res = next((json.loads(l) for l in t.splitlines() if l.startswith('{"status"')), {"status": "crash/timeout"})
    c = [{"same": a[0], "dual": a[1], "gap": a[2], "fixed": int(a[3]) + int(a[4]), "tight": int(a[5]) + int(a[6]), "newly": int(a[7]), "work": float(a[8]), "sec": float(a[9])} for a in PAT.findall(t)]
    fl = [{"work": float(a), "sec": float(b)} for a, b in FAIL.findall(t)]
    ni = re.findall(r"restart check: newly fixed (\d+), integer columns (\d+), free at the root (\d+)", t)
    row = {"problem": p, "status": res["status"], "time": res.get("time"), "root_lp_time": res.get("root_lp_time"), "center": c, "fail": fl, "check": ni[:1], "restarts": len(re.findall(r"^MIP: restart \d+ \(", t, re.M))}
    with lk:
        with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
    print(p, row["status"], row["time"], "中心", [(a["fixed"], a["tight"], a["sec"]) for a in c], "失敗", [a["sec"] for a in fl], flush=True)
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 2) as ex: list(ex.map(go, P))
print("済み", sum(1 for _ in open(OUT)), "/", len(P))
