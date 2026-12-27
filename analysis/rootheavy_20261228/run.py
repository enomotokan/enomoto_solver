"""根が重い 6 問の計測 (README)。python3 run.py <作業木> <段> [問題 ...]
段 mip: 4T・600 秒・種 1 を 1 走ずつ直列に。標準エラーの各行の頭にプロセスの始めからの秒を付けて logs/ に残す (コミットしない)。
段 dump: 前処理の後の LP (4T、対称性の行まで) を書き出して止める。
段 lp: 書き出した LP を解き方ごとに 1T で。ARMS の順、LPN 本ずつ同時に。秒の上限 LPT。
計測中の印を置く。結果は res_mip.jsonl・res_dump.jsonl・res_lp.jsonl、済んだ組はとばす。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = Path(sys.argv[1]).resolve(); ST = sys.argv[2]
P = sys.argv[3:] or ["supportcase42", "ns1644855", "ns1760995", "neos-2075418-temuka", "savsched1", "supportcase19"]
LPD = Path(os.environ.get("LPD", WT.parent / "rh_lp")); LPD.mkdir(exist_ok=True); LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
MARK = MAIN / ".git/measuring"; MARK.write_text(f"pid {os.getpid()}\nwhat rootheavy {ST}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base["OPENBLAS_NUM_THREADS"] = "1"
SRC = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
OUT = D / f"res_{ST}.jsonl"; done = {(r["p"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); LK = threading.Lock()
def put(r):
    with LK:
        open(OUT, "a").write(json.dumps(dict(r, src=SRC, at=time.strftime("%m-%d %H:%M")), ensure_ascii=False) + "\n"); print(json.dumps(r, ensure_ascii=False)[:400], flush=True)
def mip(p, arm, env, tl):
    if (p, arm) in done: return
    e = dict(base, PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="4", **env); t0 = time.time()
    q = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / f".miplib_cache/{p}.mps"), "--time-limit", str(tl), "--threads", "4"], env=e, cwd="/", stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
    so = []; th = threading.Thread(target=lambda: so.extend(q.stdout)); th.start()
    with gzip.open(LOGS / f"{arm}_{p}.log.gz", "wt") as f:
        for l in q.stderr: f.write(f"{time.time() - t0:8.2f} {l}")
    q.wait(); th.join(); js = [l for l in so if l.startswith("{")]
    put(dict(p=p, arm=arm, wall=round(time.time() - t0, 1), rc=q.returncode, result=json.loads(js[-1]) if js else None))
if ST == "mip":
    for p in P: mip(p, "t4", {}, 600)
elif ST == "dump":
    for p in P: mip(p, "dump", {"ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3": str(LPD / f"{p}.mps"), "ENOMOTO_MIP_DEBUG_STOP_PRESOLVED": "1"}, 600)
elif ST == "lp":
    T = os.environ.get("LPT", "600"); TB = os.environ["TB"]; R = MAIN / "analysis/rootlp_20261224"; hl = str(MAIN / "analysis/rootlp_iter_20261211/hlp.py")
    def lp(pa):
        p, a = pa
        if (p, a) in done: return
        f = str(LPD / f"{p}.mps"); e = dict(base, PYTHONPATH=str(WT / "python"))
        C = {"hs1": [sys.executable, hl, f, T, "presolve=on"], "hs0": [sys.executable, hl, f, T], "hipm": [sys.executable, hl, f, T, "presolve=on", "solver=ipm"],
             "os1": [sys.executable, str(R / "lpours.py"), f, T, "simplex"], "oipm": [sys.executable, str(R / "lpours.py"), f, T, "ipm_crossover"], "oint": [sys.executable, str(R / "lpours.py"), f, T, "interior"],
             "oauto": [sys.executable, str(R / "lpours.py"), f, T, "auto"], "os0": [TB, "--ignored", "--nocapture", "--exact", "simplex::cut_lp_debug::cut_lp_debug"]}[a]
        if a == "os0": e.update(CUTLP=str(LPD / p), CUTLP_COLD="1", CUTLP_TIME=T, LD_LIBRARY_PATH="/usr/local/lib")
        t = time.time()
        try: r = subprocess.run(C, env=e, cwd=str(WT), capture_output=True, text=True, timeout=float(T) * 1.5 + 200); s, s2 = r.stdout, r.stderr
        except subprocess.TimeoutExpired: s = s2 = ""
        if a == "os0":
            m = re.search(r"status=(\w+) iters=(\d+) time=([\d.]+)s.*obj=(\S+)", s + s2); d = dict(status=m[1], iters=int(m[2]), secs=float(m[3]), obj=m[4]) if m else dict(status="fail", err=(s + s2)[-300:])
        else:
            l = [x for x in s.splitlines() if x.startswith("{")]; d = json.loads(l[-1]) if l else dict(status="fail", err=s2[-300:])
        put(dict(p=p, arm=a, tl=T, wall=round(time.time() - t, 1), **d))
    for g in os.environ.get("ARMS", "os0,hs0;oipm,hs1;hipm,os1").split(";"):
        with ThreadPoolExecutor(int(os.environ.get("LPN", "2"))) as ex: list(ex.map(lp, [(p, a) for p in P for a in g.split(",")]))
