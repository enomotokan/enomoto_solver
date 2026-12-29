"""P58 と MIPLIB 2017 の benchmark 240 問で、幅が無限の連続列の締めの見送り (`ENOMOTO_MIP_LEROWINF_DIAG`) を数える。
python3 infscan.py <python/> <結果.jsonl> <LEROWINF の値> <秒> <スレッド数> <並べる数> [問題,..]。続きから回る。並べて回すので秒は使わない。
キャッシュになかった MPS は、使い終わりしだい消す"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
V, OUT, VAL, TL, T, J = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5], int(sys.argv[6])
M = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
P = [re.sub(r"\.mps(\.gz)?$", "", l.strip()) for l in open(M / "analysis/coll2017_20261219/raw/benchmark-v2.test") if l.strip()]
P += sorted({json.loads(l)["p"] for l in open(M / "analysis/smallnode_20261228/res_path58_seen.jsonl")} - set(P))
if len(sys.argv) > 7: P = sys.argv[7].split(",")
done = {json.loads(l)["p"] for l in open(OUT)} if OUT.exists() else set(); C = M / ".miplib_cache"; lk = threading.Lock()
def go(p):
    if p in done: return
    had = (C / f"{p}.mps").exists()
    try: mps = rb.fetch(p, C)
    except Exception as x: print(p, "取れない", x, flush=True); return
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=V, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LEROWINF=VAL, ENOMOTO_MIP_LEROWINF_DIAG="1")
    try:
        r = subprocess.run([sys.executable, str(M / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", T], env=e, capture_output=True, text=True, cwd="/", timeout=float(TL) * 4 + 300)
        d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
        c = [json.loads(l[9:]) for l in r.stderr.splitlines() if l.startswith("LEROWINF {")]; er = r.stderr
    except subprocess.TimeoutExpired: d, c, er = {"status": "killed"}, [], ""
    if not had: Path(mps).unlink(missing_ok=True)
    x = dict(p=p, **{k: d.get(k) for k in ("status", "objective", "bound", "nodes", "time")}, inf=c[-1] if c else None, panic=er.count("panicked"))
    with lk, open(OUT, "a") as f: f.write(json.dumps(x, ensure_ascii=False) + "\n")
with ThreadPoolExecutor(J) as ex: list(ex.map(go, P))
print("SCANDONE")
