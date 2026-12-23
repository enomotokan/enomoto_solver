"""支配のカット (ROWSYMH の g) が木で使えるかと、使えない理由を P58 で数える (1T・種 1)。python3 reason_scan.py 出力.jsonl [並べる数] [作業木] [秒]
試作 ENOMOTO_MIP_DOMROWMAP=1 を入れた求解を、理由の行 `ROWSYMH dom base: ... rows detected ...` (主の木) が出た所か、秒の上限で止める (自分で始めた子だけ)。
行の突き合わせは時間によらない。今の版でそのまま使える問題では理由の行は出ず、終わりの行 `ROWSYMH dom: solvers usable 1` だけが出る。"""
import json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
OUT = Path(sys.argv[1]); NP = int(sys.argv[2]) if len(sys.argv) > 2 else 4
WT = Path(sys.argv[3]) if len(sys.argv) > 3 else MAIN; TL = float(sys.argv[4]) if len(sys.argv) > 4 else 40
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
P = [x[0] for x in json.load(open(D.parent / "dynparam_20261223/jobs_dc.json"))] + ["supportcase40"]
P = list(dict.fromkeys(P))
done = {r["problem"] for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DOMROWMAP="1")
lock = threading.Lock()
def run(p):
    mps = rb.fetch(p, MAIN / ".miplib_cache"); t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
    r = {"problem": p, "grow": None, "base": [], "dom": None, "end": "eof"}
    for l in pr.stderr:
        if (g := re.search(r"G_row for the heuristic: (\d+) generators", l)): r["grow"] = max(r["grow"] or 0, int(g[1]))
        elif "ROWSYMH dom base:" in l:
            t = l.split("not a part; ")[1].strip()
            if t not in r["base"]: r["base"].append(t)
            if "rows detected" in t: r["end"] = "base"; break
        elif "ROWSYMH dom:" in l: r["dom"] = l.split("dom: ")[1].strip()
    pr.kill(); pr.wait(); r["t"] = round(time.time() - t0, 1)
    with lock, open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    return r
with ThreadPoolExecutor(NP) as ex:
    for r in ex.map(run, [p for p in P if p not in done]): print(r["problem"], r["grow"], r["end"], r["base"][-1:], (r["dom"] or "")[:60], r["t"], flush=True)
