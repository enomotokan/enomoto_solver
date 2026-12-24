"""CLQTAB・CLQEXT_ROWS の既定化で根のカットの輪の伸びが変わる問題を、benchmark 240 と coll2017 の根だけで数える (HEAD5 の依頼、2026-12-24)。
python3 clqcount.py [種=1] [分=110] [問題...] → res_s<種>.jsonl (続きから)。
先端 ../es_tip7 (d9a35ed7f6) の既定 (def) と off2 (CLQTAB=0 + CLQEXT_ROWS=0) の 2 腕。1T・ノード 1・120 秒、4 本並列 (秒は参考)。
analysis/gapnow_20261223/vbcount/vbcount.py と同じ問題の一覧・取り方。[分] を過ぎたら新しい問題を始めない (区切りで push するため)。
off2 は、def のログでクリーク拡張にも衝突グラフにも行から作った辺が 0 本なら回さない (2 つの札が触れるものがない)。"""
import atexit, json, os, re, signal, subprocess, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]; WT = ROOT.parent / "es_tip7"; TL = 120
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 1; MIN = float(sys.argv[2]) if len(sys.argv) > 2 else 110
OUT = D / f"res_s{SEED}.jsonl"; FULL = ROOT.parent / "eilbis_wide"; FULL.mkdir(exist_ok=True); DL = FULL / "dl"; DL.mkdir(exist_ok=True)
m240 = {r["problem"] for r in map(json.loads, open(ROOT / "analysis/bigm_20261209/scan.jsonl_0")) if "miplib240" in r["sets"]}
coll = set(json.load(open(ROOT / "analysis/coll2017_20261219/problems.json"))["all"])
p58 = {r["problem"] for r in map(json.loads, open(ROOT / "analysis/slow_coll_20261219/zhroot/zhroot.jsonl")) if "p58" in r["sets"]}
ARMS = {"def": {}, "off2": {"ENOMOTO_MIP_CLQTAB": "0", "ENOMOTO_MIP_CLQEXT_ROWS": "0"}}
MARK = ROOT / ".git/measuring"; T0 = time.time(); LOCK = threading.Lock()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_T_MIP_SEED=str(SEED))
def fetch(p):
    c = ROOT / f".miplib_cache/{p}.mps"
    if c.exists(): return c, False
    g = DL / f"{p}.mps.gz"
    if not g.exists():
        with urllib.request.urlopen(f"https://miplib.zib.de/WebData/instances/{p}.mps.gz", timeout=300) as r: (DL / f"{p}.part").write_bytes(r.read())
        (DL / f"{p}.part").rename(g)
    return g, True
def run(p, mps, arm):
    err = FULL / f"{p}_{arm}_s{SEED}.err"; t0 = time.time(); early = False
    with open(err, "w") as f:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"], env=dict(env0, **ARMS[arm]), stdout=subprocess.PIPE, stderr=f, text=True, cwd="/", start_new_session=True)
        try: so, _ = pr.communicate(timeout=TL + 300)
        except subprocess.TimeoutExpired: os.killpg(pr.pid, signal.SIGKILL); so, _ = pr.communicate(); early = "hang"
    t = err.read_text(errors="replace"); err.unlink()
    res = next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), {})
    g = lambda rx, cast=str: (lambda m: cast(m.group(1)) if m else None)(re.search(rx, t))
    return dict(status=early or res.get("status", "crash"), rc=pr.returncode, wall=round(time.time() - t0, 1), **{k: res.get(k) for k in ("objective", "bound", "root_bound", "root_lp_value", "time")},
                loop0=re.findall(r"cut loop done: (\d+) cuts added, (\d+) in LP, pool \d+ cuts .*?obj (\S+) -> (\S+)", t)[:4], rst=len(re.findall(r"MIP: restart \d+ \(", t)),
                probe=g(r"cut selection probe \(\d+ rounds\): (.*)"), probe_work=g(r"TIMEDEP c: probe work (\S+) of budget", float), root_iters=g(r"MIP: root LP \S+ \((\d+) iters", int),
                clqext=g(r"clique extension: (\d+ rows extended, \d+ nonzeros)"), edge_rows=[int(x) for x in re.findall(r"CUTMIX clique edges total \d+ rows (\d+)", t)][:6],
                sep=round(sum(map(float, re.findall(r"cut round \d+: \d+ cuts \(of \d+, sep (\S+)s", t))), 2))
def job(p):
    if time.time() - T0 > MIN * 60: return
    rec = dict(problem=p, seed=SEED, sets=[k for k, s in (("p58", p58), ("m240", m240), ("coll", coll)) if p in s]); tmp = False
    try:
        mps, tmp = fetch(p); rec["def"] = run(p, mps, "def"); d = rec["def"]
        if d["clqext"] is None and not any(d["edge_rows"]): rec["off2_skipped"] = True
        else: rec["off2"] = run(p, mps, "off2")
    except Exception as e: rec["error"] = repr(e)[:200]
    if tmp: mps.unlink(missing_ok=True)
    with LOCK:
        open(OUT, "a").write(json.dumps(rec) + "\n")
        print(time.strftime("%H:%M:%S"), p, rec.get("error"), {a: [rec[a][k] for k in ("status", "root_bound", "time")] for a in ARMS if a in rec}, flush=True)
if __name__ == "__main__":
    if MARK.exists(): sys.exit("ほかの計測中")
    MARK.write_text(f"pid {os.getpid()}\nwhat eilbis clqcount s{SEED}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
    done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
    P = sys.argv[3:] or sorted(p58) + sorted((m240 | coll) - p58)
    with ThreadPoolExecutor(4) as ex: list(ex.map(job, [p for p in P if p not in done]))
    done = {json.loads(l)["problem"] for l in open(OUT)}; print("rest", len([p for p in P if p not in done]))
