"""ERRENS (ra) が働く問題を数える。秒は比べない (並列で回す)。python3 scan.py 作業木 出力.jsonl 種 スレッド 上限秒 並列 一覧.txt
判定の行 (-> run / -> restart now) と、先に回した後の行 (improved / did not improve) を拾う。先に回した後の行が出るか、木が 100 ノードを越えたら止める
(木の中の再スタートの後の根で初めて働く場合は数え落とす)。"""
import json, os, re, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; WT, OUT, SD, TH, TL, NP, LS = sys.argv[1:8]; TL = float(TL)
done = {(d["p"], d["s"], d["th"]) for d in map(json.loads, open(OUT))} if os.path.exists(OUT) else set(); L = threading.Lock()
def one(pb):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_ERRENS="ra", OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED=SD, ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LOG="1")
    p = subprocess.Popen([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{pb}.mps", "--time-limit", str(TL), "--threads", TH], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    k = threading.Timer(TL * 1.3 + 30, p.kill); k.start(); t0 = time.time()
    d = dict(p=pb, s=int(SD), th=int(TH), run=0, skip=0, end="切れた", dec=[])
    for l in p.stdout:
        if "MIP: ERRENS: early restart" in l:
            r = "run the sub-MIP" in l; d["run" if r else "skip"] += 1; d["dec"].append(l.strip()[13:])
        elif "MIP: ERRENS: the sub-MIP" in l: d.update(end="働いた", imp="did not" not in l, sec=round(time.time() - t0, 1)); break
        elif (m := re.match(r"MIP:\s+[\d.]+s nodes\s+(\d+) open", l)) and int(m[1]) > 100: d["end"] = "木"; break
        elif '"status"' in l: d["end"] = "解けた" if '"optimal"' in l else "時間"; break
    k.cancel(); p.kill(); p.wait()
    with L: open(OUT, "a").write(json.dumps(d, ensure_ascii=False) + "\n"); print(d["p"], d["run"], d["skip"], d["end"], d.get("imp"), flush=True)
with ThreadPoolExecutor(int(NP)) as ex: list(ex.map(one, [p for p in open(LS).read().split() if (p, int(SD), int(TH)) not in done]))
