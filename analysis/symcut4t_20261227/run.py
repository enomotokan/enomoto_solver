"""SYMCUT=1t・SYMFIXW=1 の比べと数え (同じ (問題, 種) の腕を続けて、順番は種ごとに入れ替え)。python3 run.py 作業木 スレッド 上限の秒 種の列 腕の列 問題の列か@ファイル → $SC_OUT (既定 res.jsonl)・logs/ (済みは飛ばす)
PB_STOP 秒を過ぎたら (問題, 種) の区切りで止まる。SC_PAR は並列数 (数えのときだけ 2 以上。秒は比べられなくなる)"""
import glob, gzip, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; WT, TH, TL = sys.argv[1:4]; SD, AR = (a.split(",") for a in sys.argv[4:6]); PB = Path(sys.argv[6][1:]).read_text().split() if sys.argv[6][0] == "@" else sys.argv[6].split(",")
ENV = {"def": {}, "sym": {"ENOMOTO_MIP_SYMCUT": "1t", "ENOMOTO_MIP_SYMFIXW": "1"}}; NAME = os.environ.get("SC_OUT", "res.jsonl"); OUT = D / NAME; LG = D / "logs" / NAME[:-6]; LG.mkdir(exist_ok=True, parents=True); T0 = time.time(); LOCK = threading.Lock()
SOLU = json.loads((R / "analysis/protoscreen_20261124/solu.json").read_text()); REV = Path(WT, "REV").read_text()[:10]
done = {(r["p"], r["s"], r["th"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
def pair(k):
    pb, s = k
    if time.time() - T0 > float(os.environ.get("PB_STOP", "1e9")): return
    for a in (AR if int(s) % 2 else AR[::-1]):
        if (pb, int(s), int(TH), a) in done: continue
        f = glob.glob(f"{R}/.miplib_cache/{pb}.mps*")[0]; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ENV[a], OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LOG="1")
        q = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", TL, "--threads", TH], env=env, capture_output=True, text=True, errors="replace"); e = q.stderr
        gzip.open(LG / f"{pb}_s{s}_t{TH}_{a}.log.gz", "wt").write(e); res = next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith("{")), {})
        r = dict(p=pb, s=int(s), th=int(TH), arm=a, tl=float(TL), rev=REV, rc=q.returncode, **{k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time")},
                 rst=[int(x) for x in re.findall(r"MIP: restart \d+: pseudocost observations: .*; nodes (\d+)", e)], keeps=re.findall(r"orbital fixing after the restart keeps (\d+) of (\d+)", e),
                 cut=re.findall(r"SYMCUT: restart (\d+): (\d+) generators hold in the rows, (\d+) with .*?\(of (\d+)", e), fixw=re.findall(r"SYMFIXW: restart (\d+): (\d+) bounds copied .*?\((\d+) integer columns fixed, (\d+) generators, (\d+) crossed", e), panic="panicked" in e)
        with LOCK: print({k: r[k] for k in ("p", "s", "arm", "status", "time", "nodes", "bound", "objective", "rst", "keeps", "cut", "fixw", "panic", "rc")}, flush=True); open(OUT, "a").write(json.dumps(r) + "\n")
with ThreadPoolExecutor(int(os.environ.get("SC_PAR", "1"))) as ex: list(ex.map(pair, [(p, s) for s in SD for p in PB]))
