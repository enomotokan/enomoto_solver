"""2 つの版で最後まで (節点の上限つき) 解き、状態・節点・目的値・下界・ログの行が同じかを見る。
python3 path.py <基準の作業木> <新しい作業木> <出力 jsonl> <並列> <スレッド> <節点の上限> <秒の上限> <問題ファイル>  (種 1、続きから回る)"""
import json, os, re, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
M = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(M / "scripts")); import run_miplib_benchmark as rb
B, N, OUT, W, T, ND, TL, PF = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6], sys.argv[7], Path(sys.argv[8])
done = {(r["p"], r["t"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); LK = threading.Lock()
CODE = "import sys, time; from pathlib import Path; from enomoto_solver import benchmark_highs as bh; m = bh._read_our_model(Path(sys.argv[1]))[0]; t = time.time(); r = m.solve(None, False, float(sys.argv[4]), 1e-4, int(sys.argv[3]), int(sys.argv[2])); print('RES', repr({k: (__import__('hashlib').md5(repr(v).encode()).hexdigest()[:10] if isinstance(v, (list, dict)) else v) for k, v in r.items() if 'time' not in k and 'sec' not in k}), '|', time.time() - t)"
def one(V, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(V / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_DEBUG_PRESOLVE_HASH="1")
    p = subprocess.run([sys.executable, "-c", CODE, str(mps), T, ND, TL], env=env, capture_output=True, text=True, errors="replace", cwd="/")
    m = re.search(r"^RES (.*) \| ([\d.]+)$", p.stdout, re.M)
    return (m[1], float(m[2])) if m else (p.stderr[-300:], 0.0), [l for l in p.stderr.splitlines() if l.startswith("PRESOLVE_HASH")]
def run(p):
    if (p, T) in done: return
    mps = rb.fetch(p, M / ".miplib_cache"); (a, ta), ha = one(B, mps); (b, tb), hb = one(N, mps)
    r = dict(p=p, t=T, same=a == b, hash=ha == hb, nh=[len(ha), len(hb)], a=a, b=None if a == b else b, tb=round(ta, 2), tn=round(tb, 2))
    with LK: open(OUT, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, r["same"], r["hash"], r["nh"], r["tb"], r["tn"], a[:170], "" if a == b else b[:170], flush=True)
with ThreadPoolExecutor(W) as ex: list(ex.map(run, PF.read_text().split()))
print("### 済み")
