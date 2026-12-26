"""最初の根のカットのループの終わりまで回して止め、2 段目に入ったか・根の値・手間を拾う (道筋は変えない、既存の環境変数だけ)。
python3 ph2.py 作業木 出力.jsonl 種の列 腕の列 上限の秒 並列 問題の一覧.txt。腕 def = 今の既定 (2 段目の平行度の上限なし)、h3 = 上限 0.3"""
import json, os, re, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; WT, OUT, SD, AR, TL, NP, LS = sys.argv[1:8]; TL = float(TL)
ARMS = {"def": {}, "h3": {"ENOMOTO_T_MIP_CUT_PHASE2_MAXPAR": "0.3"}}
done = {(d["p"], d["s"], d["arm"]) for d in map(json.loads, open(OUT))} if os.path.exists(OUT) else set(); L = threading.Lock()
def one(j):
    pb, s, a = j
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[a], OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1")
    p = subprocess.Popen([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{pb}.mps", "--time-limit", str(TL), "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    k = threading.Timer(TL * 1.3 + 30, p.kill); k.start()
    d = dict(p=pb, s=s, arm=a, ph2=False, end="切れた"); t0 = time.time()
    for l in p.stdout:
        if m := re.search(r"cut round (\d+): (\d+) cuts \(of (\d+),.*LP rows (\d+).*\(([\d.]+)s\)$", l): d.update(rounds=int(m[1]) + 1, last=int(m[2]), rows=int(m[4]), sec=float(m[5]))
        if m := re.search(r"strong cuts at the round limit: LP (\S+) -> (\S+),", l): d.update(ph2=True, p1=float(m[2]))
        if m := re.search(r"cut loop phase 2 .*\(([\d.]+)s\)", l): d.update(ph2=True, t1=float(m[1]))
        if m := re.search(r"cut loop done: (\d+) cuts added, (\d+) in LP, pool (\d+).*obj (\S+) -> (\S+)", l): d.update(end="終", added=int(m[1]), inlp=int(m[2]), pool=int(m[3]), lp0=float(m[4]), root=float(m[5]), wall=round(time.time() - t0, 2)); break
        if '"status"' in l: d.update(end="ループなし"); break
    try: d["cpu"] = round(sum(int(x) for x in open(f"/proc/{p.pid}/stat").read().rsplit(")", 1)[1].split()[11:13]) / os.sysconf("SC_CLK_TCK"), 2)
    except OSError: pass
    k.cancel(); p.kill(); p.wait()
    with L: open(OUT, "a").write(json.dumps(d, ensure_ascii=False) + "\n"); print(d, flush=True)
J = [(p, int(s), a) for p in open(LS).read().split() for s in SD.split(",") for a in AR.split(",")]
with ThreadPoolExecutor(int(NP)) as ex: list(ex.map(one, [j for j in J if j not in done]))
