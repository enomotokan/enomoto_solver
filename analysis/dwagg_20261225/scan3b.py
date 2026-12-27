"""「同じ形のブロックが 2 つ以上」の条件を外したら (count_y.patch の文字 `y`)、いま「no blocks」の問題のうち何問で新しくブロックが見つかり、集約なしの下界がどこまで行くか (数えるだけ)。
python3 scan3b.py <count_y.patch を当てた版>/python 秒 並列数 → scan3b.jsonl (ログは scan3b_logs/、git には入れない)
1T 種 1、`1vhcey`。見つからなければその場で止め、見つかれば時間いっぱい解く。並列なので秒は比べない。続きから回る。"""
import json, os, re, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; H = Path(__file__).resolve().parent; OUT = H / "scan3b.jsonl"; LOG = Path("/home/user/wk/logs_3b"); LOG.mkdir(exist_ok=True)
Q = [(d["problem"], f == "scan58.jsonl") for f in ("scan58.jsonl", "scan240.jsonl") for d in map(json.loads, open(H / f)) if d.get("found") is False]
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
PY, TL, K = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); lock = threading.Lock()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DWBOUND="1vhcey")
def one(a):
    p, p58 = a
    if p in done: return
    t0 = time.time(); r = dict(problem=p, p58=p58); keep = []; found = None
    q = subprocess.Popen([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", str(TL), "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    tm = threading.Timer(TL * 1.5 + 60, q.kill); tm.start()
    for l in q.stdout:
        if "DWBOUND" in l: keep.append(l)
        m = re.search(r"DWBOUND start: (.*?), work (\S+) of root (\S+)", l)
        if m and found is None:
            found = not m[1].startswith("no blocks"); r.update(found=found, what=m[1], det=float(m[2]), root=float(m[3]))
            if not found: q.kill(); break
        if l.startswith("{"):
            try: r["result"] = {k: v for k, v in json.loads(l).items() if k != "warn"}
            except Exception: pass
    q.wait(); tm.cancel(); r["wall"] = round(time.time() - t0, 1)
    if found:
        (LOG / f"{p}.log").write_text("".join(keep)); s = "".join(keep)
        r["gave"] = [float(x) for x in re.findall(r"DWBOUND: lower bound (\S+) found", s)]
        r["turns"] = re.findall(r"turn (\d+): work (\S+) \(.*?bound (\S+) -> (\S+), own (\S+), limit ([^\s,]+)", s)[-3:]
    with lock, open(OUT, "a") as f: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, r.get("what") or "?", len(r.get("gave", [])), r["wall"], flush=True)
with ThreadPoolExecutor(K) as ex: list(ex.map(one, Q))
print("DONE")
