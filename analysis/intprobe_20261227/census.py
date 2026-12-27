"""INTPROBE の数え: 根のカットのループが終わったら打ち切り、締まった列と根の LP の値を記録する (解かない)。
python3 census.py res.jsonl <作業木> 札 値 並列数 秒 問題...  (札なしは値を - にする。続きから回る)"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
OUT, WT, TAG, VAL, NP, TL = sys.argv[1], Path(sys.argv[2]).resolve(), sys.argv[3], sys.argv[4], int(sys.argv[5]), float(sys.argv[6]); P = sys.argv[7:]
MAIN = Path(__file__).resolve().parents[2]
done = {(r["tag"], r["problem"]) for r in map(json.loads, open(OUT))} if os.path.exists(OUT) else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1")
if VAL != "-": env["ENOMOTO_MIP_INTPROBE"] = VAL
LK = threading.Lock()
def go(p):
    if (TAG, p) in done: return
    t0 = time.time(); q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", "600", "--threads", "1"], env=env, cwd="/", stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    late = []; tm = threading.Timer(TL, lambda: (late.append(1), q.kill())); tm.start()
    threading.Thread(target=q.stdout.read, daemon=True).start()
    r = {"tag": TAG, "problem": p, "lp": None, "cut": None, "a": [], "a_cols": [], "b": [], "end": "solved"}
    for l in q.stderr:
        if r["lp"] is None and (m := re.match(r"MIP: root LP ([-+\d.e]+) \(", l)): r["lp"] = float(m[1])
        elif "INTPROBE a: column" in l:
            m = re.search(r"column (\d+) \(cost (\S+), (\d+) nonzeros\): \[(\S+), (\S+)\] -> \[(\S+), (\S+)\]", l); r["a_cols"].append(m.groups())
        elif "INTPROBE a:" in l: r["a"].append(l.strip()[17:])
        elif "INTPROBE b:" in l: r["b"].append(l.strip()[17:])
        elif l.startswith("MIP: cut loop done"):
            m = re.search(r"obj (\S+) -> (\S+)", l); r["cut"] = float(m[2]) if m else None; r["end"] = "cut loop"; q.kill(); break
    tm.cancel(); q.kill(); q.wait(); r["end"] = "timeout" if late and r["end"] != "cut loop" else r["end"]; r["wall"] = round(time.time() - t0, 1)
    with LK: open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(time.strftime("%H:%M:%S"), p, r["end"], r["wall"], len(r["a_cols"]), flush=True)
with ThreadPoolExecutor(NP) as ex: list(ex.map(go, P))
