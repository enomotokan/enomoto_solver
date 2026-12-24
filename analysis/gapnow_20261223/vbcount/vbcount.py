"""VB_IMPL + VB_ROWIMPL を benchmark 240 (P58 を含む) と coll2017 (372 問) の根だけで数える: python3 vbcount.py [分=100] [問題...] → res.jsonl (続きから)。
1T・種 1・ノード 1・120 秒、4 本並列 (秒は参考)。版は ../BUILD に診断だけの vbndiag.patch を当てたもの (作業木 es_vbdiag、ENOMOTO_MIP_VBN_DIAG=1 で周ごとの VBN 行を出す)。
- vb を先に回し、外側の根で増えた変数上下限が 0 本なら止める (道筋は def と同じ)。SAME の問題だけは 0 本でも両方を最後まで回して、同じことを確かめる。
- 2 時間ごとに push するため、[分] を過ぎたら新しい問題を始めない。"""
import atexit, json, os, re, signal, subprocess, sys, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]; WT = ROOT.parent / "es_vbdiag"; TL = 120; MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 100
OUT = D / "res.jsonl"; FULL = ROOT.parent / "gapnow_vb"; FULL.mkdir(exist_ok=True); DL = FULL / "dl"; DL.mkdir(exist_ok=True)
m240 = {r["problem"] for r in map(json.loads, open(ROOT / "analysis/bigm_20261209/scan.jsonl_0")) if "miplib240" in r["sets"]}
coll = set(json.load(open(ROOT / "analysis/coll2017_20261219/problems.json"))["all"])
p58 = {r["problem"] for r in map(json.loads, open(ROOT / "analysis/slow_coll_20261219/zhroot/zhroot.jsonl")) if "p58" in r["sets"]}
SAME = {"air05", "p200x1188c", "neos-850681", "sp98ir", "enlight_hard", "pigeon-10", "n2seq36f", "mas74"}
ARMS = {"vb": {"ENOMOTO_MIP_VB_IMPL": "1", "ENOMOTO_MIP_VB_ROWIMPL": "1"}, "def": {}}
MARK = ROOT / ".git/measuring"; T0 = time.time(); LOCK = threading.Lock()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_SEPSTAT="1", ENOMOTO_MIP_VBN_DIAG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_T_MIP_SEED="1")
VBN = re.compile(r"VBN restart (\d+) obj (\S+) cands (\S+) (\S+) chosen (\S+) (\S+) act (\S+) (\S+) gain (\S+) (\S+) septicks (\S+) ticks (\S+) iters (\S+) rows (\S+) t (\S+)")
def fetch(p):
    c = ROOT / f".miplib_cache/{p}.mps"
    if c.exists(): return c, False
    g = DL / f"{p}.mps.gz"
    if not g.exists():
        with urllib.request.urlopen(f"https://miplib.zib.de/WebData/instances/{p}.mps.gz", timeout=300) as r: (DL / f"{p}.part").write_bytes(r.read())
        (DL / f"{p}.part").rename(g)
    return g, True
def run(p, mps, arm, full):
    err = FULL / f"{p}_{arm}.err"; t0 = time.time(); early = False
    with open(err, "w") as f:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"], env=dict(env0, **ARMS[arm]), stdout=subprocess.PIPE, stderr=f, text=True, cwd="/", start_new_session=True)
        while True:
            try: so, _ = pr.communicate(timeout=1 if arm == "vb" and not full and not early else TL + 300 - (time.time() - t0)); break
            except subprocess.TimeoutExpired:
                if time.time() - t0 > TL + 290: os.killpg(pr.pid, signal.SIGKILL); so, _ = pr.communicate(); early = "hang"; break
                a = added(err.read_text(errors="replace"))
                if a and a[1] is not None:
                    if a[0] + a[1] == 0: os.killpg(pr.pid, signal.SIGKILL); so, _ = pr.communicate(); early = "none"; break
                    full = True
    t = err.read_text(errors="replace"); a = added(t)
    res = next((json.loads(l) for l in reversed(so.splitlines()) if l.startswith("{")), {})
    vbn = [[float(x) for x in m] for m in VBN.findall(t)]
    fam = {}
    for k, c, ch, g in re.findall(r"SEPLEARN root restarts 0 root (\w+)\s+calls \d+ cands (\d+) chosen (\d+) act1 \d+ gain \S+ \((\S+)%\)", t):
        if k not in fam and int(c): fam[k] = [int(c), int(ch), float(g)]
    return dict(status=early or res.get("status", "crash"), rc=pr.returncode, added=a, wall=round(time.time() - t0, 1), **{k: res.get(k) for k in ("objective", "bound", "root_bound", "root_lp_value", "time")},
                rst=len(re.findall(r"cut loop done", t)), loop0=re.findall(r"cut loop done: (\d+) cuts added, (\d+) in LP, pool \d+ cuts .*?obj (\S+) -> (\S+)", t)[:4], fam=fam,
                sep=round(sum(map(float, re.findall(r"cut round \d+: \d+ cuts \(of \d+, sep (\S+)s", t))), 2), vbn=vbn[:150])
def added(t):
    """外側の最初の根で増えた数 [行 1 本から, 含意から]、表がまだなら None"""
    r = re.search(r"VB_ROWIMPL: (\d+) variable bounds", t); i = re.search(r"VB_IMPL: (\d+) variable bounds from (\d+)", t); b = re.search(r"VBN table base (\d+)", t)
    return [int(r[1]), int(i[1]) if i else None, int(b[1]) if b else None, int(i[2]) if i else None] if r else None
def job(p):
    if time.time() - T0 > MIN * 60: return
    rec = dict(problem=p, sets=[k for k, s in (("p58", p58), ("m240", m240), ("coll", coll)) if p in s]); tmp = False
    try:
        mps, tmp = fetch(p); rec["vb"] = run(p, mps, "vb", p in SAME)
        if rec["vb"]["status"] != "none": rec["def"] = run(p, mps, "def", True)
    except Exception as e: rec["error"] = repr(e)[:200]
    if tmp: mps.unlink(missing_ok=True)
    with LOCK:
        open(OUT, "a").write(json.dumps(rec) + "\n")
        print(time.strftime("%H:%M:%S"), p, rec.get("error"), {a: [rec[a][k] for k in ("status", "added", "root_bound", "time")] for a in ARMS if a in rec}, flush=True)
if __name__ == "__main__":
    if MARK.exists(): sys.exit("ほかの計測中")
    MARK.write_text(f"pid {os.getpid()}\nwhat gapnow vbcount\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
    done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
    P = sys.argv[2:] or sorted(p58) + sorted((m240 | coll) - p58)
    with ThreadPoolExecutor(4) as ex: list(ex.map(job, [p for p in P if p not in done]))
    done = {json.loads(l)["problem"] for l in open(OUT)}; print("rest", len([p for p in P if p not in done]))
