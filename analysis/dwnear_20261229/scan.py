"""「近い形」に緩めた DWBOUND の検出が、どの段で何問に当たるか (検出だけ、解かない): python3 scan.py <near.patch を当てた版>/python 秒 並列数 [スレッド数] → scan.jsonl
文字 `k` の `DWNEAR` の行を集め、最初の `DWBOUND start:` で止める。元の並びは 256 問 (scan58 + scan240)、q1・q2 は元の並びでいま働く 25 問。続きから回る。並列なので秒は比べない。"""
import json, os, re, subprocess, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; H = Path(__file__).resolve().parent; OUT = H / "scan.jsonl"; C = R / ".miplib_cache"
B = [json.loads(l) for f in ("scan58", "scan240") for l in open(R / f"analysis/dwagg_20261225/{f}.jsonl")]
PY, TL, K = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); TH = sys.argv[4] if len(sys.argv) > 4 else "1"
Q = [d["problem"] for d in B] if TH == "1" else []
for d in B:
    if d.get("found"):
        for q in "12":
            f = C / f"{d['problem']}__q{q}.mps"
            if not f.exists(): subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(C / f"{d['problem']}.mps"), str(f), q], check=True)
            Q.append(f.stem)
done = {(r["problem"], r["threads"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set(); lock = threading.Lock()
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_DWBOUND="1vhcenk")
def one(p):
    if (p, TH) in done: return
    t0 = time.time(); r = dict(problem=p, threads=TH, reached=False, near={})
    q = subprocess.Popen([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(C / f"{p}.mps"), "--time-limit", str(TL), "--threads", TH], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    tm = threading.Timer(TL * 1.5 + 60, q.kill); tm.start()
    for l in q.stdout:
        if l.startswith("DWNEAR\t"):
            t = l.split("\t")[1:]; r["near"][t[0]] = dict(zip(("keep", "blocks", "shapes", "mated", "link", "tw", "ln"), [t[1]] + [int(x) for x in t[2:]]))
        m = re.search(r"DWBOUND start: .*?, work (\S+) of root (\S+)", l)
        if m: r.update(reached=True, det=float(m[1]), root=float(m[2])); q.kill(); break
        if l.startswith("{"):
            try: d = json.loads(l); r["status"] = d.get("status")
            except Exception: pass
    q.wait(); tm.cancel(); r["wall"] = round(time.time() - t0, 1)
    with lock, open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(p, r["reached"], sorted(r["near"]), r["wall"], flush=True)
with ThreadPoolExecutor(K) as ex: list(ex.map(one, Q))
print("DONE")
