"""P58 の外の 240 問で、組み込みの検出 (`DWBOUND start:`) がブロックを見つける問題を数える: python3 scan240.py <版>/python 秒 並列数 → scan240.jsonl
1T 種 1 で解き、最初の検出の行が出たら止める (木に入らずに終わる・時間内に木に入らない問題はそう書く)。並列なので秒は比べない。続きから回る。
環境変数 P58=1 なら、代わりに P58 の問題を `1vhce` で数えて scan58.jsonl に書く。"""
import json, os, re, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; H = Path(__file__).resolve().parent; OUT = H / "scan240.jsonl"
P58 = {x[0] for x in json.load(open(H / "jobs_p58.json"))}
Q = [p for p in json.load(open(R / "analysis/rel240f_20261223/problems.json"))["all"] if p not in P58]
E58 = bool(os.environ.get("P58"))
if E58: Q, OUT = sorted(P58), H / "scan58.jsonl"
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
PY, TL, K = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); lock = threading.Lock()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DWBOUND="1vhce" if E58 else "1vhc")
def one(p):
    if p in done: return
    t0 = time.time(); r = dict(problem=p)
    q = subprocess.Popen([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", str(TL), "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    tm = threading.Timer(TL * 1.5 + 60, q.kill); tm.start()
    for l in q.stdout:
        m = re.search(r"DWBOUND start: (.*?), work (\S+) of root (\S+)", l)
        if m: r.update(found=not m[1].startswith("no blocks"), what=m[1], det=float(m[2]), root=float(m[3]), line=l.strip()); q.kill(); break
        if l.startswith("{"):
            try: z = json.loads(l); r.update(status=z["status"], nodes=z["nodes"], time=z["time"])
            except Exception: pass
    q.wait(); tm.cancel(); r["wall"] = round(time.time() - t0, 1)
    with lock, open(OUT, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r.get("what") or r.get("status") or "?", r["wall"], flush=True)
with ThreadPoolExecutor(K) as ex: list(ex.map(one, Q))
print("DONE")
