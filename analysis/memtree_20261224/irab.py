"""2 つの .so の道筋と命令数の比べ。python3 irab.py <path|ir> <出力 jsonl> <base,new,…> <問題,…> [秒 60] [並列 4] [種 1]
- 版は /home/user/es_ab/<版>/python。
- path: 普段の速さで、ログつき。ノード・目的値・ticks の total・lp_iters を残す (秒は並列なので比べに使わない)。
- ir: valgrind --tool=cachegrind (キャッシュの模擬なし)、ログなし。時計は slowclk.c で 1/60 (analysis/dynparam_20261223/sweep_lp)。
続きから回る (版は .so の md5 で区別する)。終わりに問題ごとの一致と命令数の比を出す。"""
import hashlib, json, math, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
KIND, OUT, ARMS, PROBS = sys.argv[1], Path(sys.argv[2]), sys.argv[3].split(","), sys.argv[4].split(",")
TL = float(sys.argv[5]) if len(sys.argv) > 5 else 60; P = int(sys.argv[6]) if len(sys.argv) > 6 else 4
SEEDS = sys.argv[7].split(",") if len(sys.argv) > 7 else ["1"]
AB = Path("/home/user/es_ab"); SO = AB / "slowclk.so"
subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", str(SO), str(WT / "analysis/dynparam_20261223/sweep_lp/slowclk.c")], check=True)
MD = {a: hashlib.md5(next((AB / a / "python/enomoto_solver").glob("_core*.so")).read_bytes()).hexdigest()[:8] for a in ARMS}
rows = [json.loads(l) for l in open(OUT)] if OUT.exists() else []
rows = [r for r in rows if r.get("tl", TL) == TL]  # 制限時間が違う結果は使い回さない (道筋が変わる問題がある。clock.md)
done = {(r["md5"], r["problem"], r["seed"], r["kind"]) for r in rows}
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(json.loads(os.environ.get("IRAB_ENV", "{}")))  # 両方の版に付ける環境変数 (例 {"ENOMOTO_MIP_NODE_LIMIT":"30"})
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0")
lock = threading.Lock()
def run(j):
    p, s, a = j
    if (MD[a], p, s, KIND) in done: return
    env = dict(env0, PYTHONPATH=str(AB / a / "python"), ENOMOTO_T_MIP_SEED=s); pre = []
    if KIND == "ir":
        env.update(LD_PRELOAD=str(SO), SLOWCLK="60", ENOMOTO_MIP_DYNCOUNT="lp"); pre = ["valgrind", "--tool=cachegrind", "--cache-sim=no", "--cachegrind-out-file=/dev/null"]
    else: env.update(ENOMOTO_MIP_LOG="1")
    t0 = time.time()
    pr = subprocess.run([*pre, sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, WT / ".miplib_cache")), "--time-limit", str(TL), "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    res = next((json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{")), {"status": "crash", "rc": pr.returncode})
    tk = re.findall(r"MIP: TICKS cpu.*?total (\d+)", pr.stderr); it = re.findall(r"MIP: +[0-9.]+s nodes.*?lp_iters (\d+)", pr.stderr); ir = re.search(r"I\s+refs:\s+([\d,]+)", pr.stderr)
    dc = next((json.loads(l[9:]) for l in pr.stderr.splitlines() if l.startswith("DYNCOUNT {")), None)
    r = {"tl": TL, "kind": KIND, "arm": a, "md5": MD[a], "problem": p, "seed": s, "status": res.get("status"), "nodes": res.get("nodes"), "objective": res.get("objective"),
         "ticks": tk[-1] if tk else None, "lp_iters": it[-1] if it else (dc and dc.get("lp_iters")), "ir": int(ir[1].replace(",", "")) if ir else None, "time": round(res.get("time") or 0, 2), "wall": round(time.time() - t0, 1)}
    with lock:
        rows.append(r)
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
with ThreadPoolExecutor(P) as ex: list(ex.map(run, [(p, s, a) for p in PROBS for s in SEEDS for a in ARMS]))
g = {(r["md5"], r["problem"], r["seed"]): r for r in rows if r["kind"] == KIND}; lg = []; bad = 0
for p in PROBS:
    for s in SEEDS:
        b = g[MD[ARMS[0]], p, s]
        for a in ARMS[1:]:
            n = g[MD[a], p, s]; same = all(b[k] == n[k] for k in ("status", "nodes", "objective", "ticks", "lp_iters")); lim = "time_limit" in (b["status"], n["status"])
            bad += not same and not lim
            q = n["ir"] / b["ir"] if KIND == "ir" and n["ir"] and b["ir"] else None
            if q and same: lg.append(math.log(q))
            print(f"{p:24s} {s} {a} {'一致' if same else '時間切れ' if lim else '**違う**'} {n['status']} nodes {b['nodes']}/{n['nodes']} it {b['lp_iters']}/{n['lp_iters']} ticks {b['ticks']}/{n['ticks']} 秒 {b['time']}/{n['time']}" + (f" 命令 {b['ir']/1e9:.2f}G 比 {q:.4f}" if q else ""))
print("違い", bad, *( [f"命令数の比 (一致した {len(lg)} 本の幾何平均) {math.exp(sum(lg)/len(lg)):.4f}"] if lg else []))
