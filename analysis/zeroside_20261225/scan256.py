"""256 問 (benchmark 240 + P58) のうち ZEROSIDE の子が始まる問題を数える: python3 scan256.py [種=1] [TL=300] → scan256.jsonl (続きから)。
環境変数 TH=4 なら 4 スレッド・1 本ずつ・`=1p`・版 es_zero4 → scan256_t4.jsonl。
ENOMOTO_MIP_ZEROSIDE=1・1T・3 本並列。外側の最初の解の行か「ZEROSIDE: started」の行が出たら止める (どちらが先かで決まる)。
end = started / incumbent / done (どちらも出ずに終わった: 解なしの証明・時間切れ)、t = 始めからの秒 (読み込みを含まないログの秒 left があれば started_left)。"""
import atexit, json, os, re, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
SEED = sys.argv[1] if len(sys.argv) > 1 else "1"; TL = sys.argv[2] if len(sys.argv) > 2 else "300"; sys.argv[1:] = ["1"]
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parent / "gapnow_20261223/vbcount")); import vbcount as V
TH = os.environ.get("TH", "1"); WT = V.ROOT.parent / ("es_zero" if TH == "1" else "es_zero4"); O = D / ("scan256.jsonl" if TH == "1" else "scan256_t4.jsonl"); LOCK = threading.Lock()
W = '''
import sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
m, _, _, _ = bh._read_our_model(Path(sys.argv[1])); print("SCAN: read", file=sys.stderr, flush=True); r = m.solve(None, False, float(sys.argv[2]), None, None, int(sys.argv[3])); print("SCAN: end", r["status"], r["objective"], r["nodes"], file=sys.stderr, flush=True)
'''
def job(p):
    if (p, SEED) in done: return
    f, _ = V.fetch(p)
    env = {k: v for k, v in V.env0.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=str(WT / "python"), ENOMOTO_T_MIP_SEED=SEED, ENOMOTO_MIP_LOG="1", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_ZEROSIDE="1" if TH == "1" else "1p")
    q = subprocess.Popen([sys.executable, "-c", W, str(f), TL, TH], env=env, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, errors="replace", cwd="/", start_new_session=True)
    k = threading.Timer(float(TL) + 600, lambda: os.killpg(q.pid, signal.SIGKILL)); k.start(); t0 = time.time(); r = dict(p=p, seed=SEED, end="crash", t=None, line="")
    for l in q.stderr:
        if l.startswith("SCAN: read"): t0 = time.time()
        e = "incumbent" if l.startswith("MIP: new incumbent") else "started" if l.startswith("MIP: ZEROSIDE: started") else "done" if l.startswith("SCAN: end") else None
        if e: r.update(end=e, t=round(time.time() - t0, 2), line=l.strip()[:200]); break
    if q.poll() is None: os.killpg(q.pid, signal.SIGKILL)
    q.wait(); k.cancel()
    with LOCK: open(O, "a").write(json.dumps(r) + "\n"); print(time.strftime("%H:%M:%S"), *r.values(), flush=True)
if __name__ == "__main__":
    if V.MARK.exists(): sys.exit("ほかの計測中")
    V.MARK.write_text(f"pid {os.getpid()}\nwhat gapnow zeroside\n"); atexit.register(lambda: V.MARK.unlink(missing_ok=True))
    done = {(r["p"], r["seed"]) for r in map(json.loads, open(O))} if O.exists() else set()
    P = sorted(V.m240 | V.p58); print(len(P), "問", flush=True)
    with ThreadPoolExecutor(3 if TH == "1" else 1) as ex: list(ex.map(job, P))
    print("### 済み")
