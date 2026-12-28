"""9 節: MIPLIB 2017 の benchmark 240 問と P58 の残りの前処理の後の大きさ (行・列・非零) を、4 通りで数える (HEAD5 の 12-28 の依頼の (3))。
腕: def (既定)、isa (`ENOMOTO_MIP_INEQ_SINGLETON_ALL=1`)、fmr (`ENOMOTO_MIP_FMELIM=ra`: Fourier-Motzkin を毎回り・どの呼び出しでも)、both (両方)。
前処理の後 (`ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=/dev/null` と `ENOMOTO_MIP_DEBUG_STOP_PRESOLVED`) で止め、ログの最後の「presolve: rows」の行を読む。
python3 scanpre.py 出力.jsonl 版 [並べる数 (既定 3)]。続きから回る。大きさは道筋で決まるので、並べて回してよい (秒は目安)。"""
import gzip, json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; OUT = Path(sys.argv[1]); WT = sys.argv[2]
sys.path.insert(0, WT + "/scripts"); import run_miplib_benchmark as rb  # noqa: E402
P = [re.sub(r"\.mps(\.gz)?$", "", l.strip()) for l in open(MAIN / "analysis/coll2017_20261219/raw/benchmark-v2.test") if l.strip()]
P += sorted({p[0] for p in json.load(open(MAIN / "analysis/acfix_20261226/pairs_p58_t1.json"))["pairs"]} - set(P))
ARMS = {"def": {}, "isa": {"ENOMOTO_MIP_INEQ_SINGLETON_ALL": "1"}, "fmr": {"ENOMOTO_MIP_FMELIM": "ra"}, "both": {"ENOMOTO_MIP_INEQ_SINGLETON_ALL": "1", "ENOMOTO_MIP_FMELIM": "ra"}}
done = set()
if OUT.exists():
    for l in open(OUT): r = json.loads(l); done.add((r["problem"], r["arm"]))
CACHE = MAIN / ".miplib_cache"; lk = threading.Lock()
PR = re.compile(r"MIP: presolve: rows (\d+) -> (\d+), free columns (\d+) -> (\d+), nonzeros (\d+) -> (\d+)")
FM = re.compile(r"^FMELIM: columns (\d+) rows removed (\d+) added (\d+) nonzeros (\d+) -> (\d+)", re.M)
def go(p):
    if all((p, a) in done for a in ARMS): return
    had = (CACHE / f"{p}.mps").exists()
    try: mps = rb.fetch(p, CACHE)
    except Exception as x: print(p, "取れない", x, flush=True); return
    for a, ex in ARMS.items():
        if (p, a) in done: continue
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_DEBUG_FMELIM="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3="/dev/null", ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1", PYTHONPATH=WT + "/python", **ex)
        try:
            r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"], env=e, capture_output=True, text=True, timeout=900, cwd="/"); t = r.stdout + "\n" + r.stderr
        except subprocess.TimeoutExpired: t = "TIMEOUT"
        m = PR.findall(t); fm = FM.findall(t)
        st = "ok" if "stopped after the presolve" in t else ("timeout" if t == "TIMEOUT" else "other")
        tm = re.search(r"presolve finished in ([\d.]+)s", t)
        row = {"problem": p, "arm": a, "status": st, "first": [int(x) for x in m[0]] if m else None, "last": [int(x) for x in m[-1]] if m else None, "calls": len(m),
               "fm": [sum(int(f[k]) for f in fm) for k in range(5)], "pre_sec": float(tm.group(1)) if tm else None}
        with lk:
            with open(OUT, "a") as f: f.write(json.dumps(row) + "\n")
        print(p, a, st, row["last"][1::2] if m else None, "FM", row["fm"][0], row["pre_sec"], flush=True)
    if not had: mps.unlink(missing_ok=True)
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 3) as ex: list(ex.map(go, P))
print("済み", sum(1 for _ in open(OUT)), "/", 4 * len(P))
