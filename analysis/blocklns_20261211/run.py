"""blocklns の計測の分担を回す: python run.py SET K。shards_SET.json の K 番目の (問題, 設定, 種, 秒) を順に解き、res_SET_sK.jsonl に足す。
途中から再開できる。ソルバーは同時に 1 つ。analysis/gentop3_20261121/run.py の写しで、違いは
(1) 設定の名前の末尾 _t1 / _t4 でスレッド数を決める、(2) OPENBLAS_NUM_THREADS=1、
(3) stderr の "BLOCKLNS" を含む行 (最後の 12 行) をいつも結果の行の "blk" に残す (どの腕が解を出したかを見るため)、
(4) 暫定解の履歴を result.trace ([[秒, 値], ...]) に残す (診断 ENOMOTO_MIP_TRACE_INC の MIP-INC 行、rel240c・primalset と同じ形。道筋は変えない)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
from cfg import CFGS  # noqa: E402
SET, k = sys.argv[1], int(sys.argv[2])
mine = json.loads((D / f"shards_{SET}.json").read_text())["shards"][k]
OUT = D / f"res_{SET}_s{k}.jsonl"
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l); done.add((r["problem"], r["cfg"], r["seed"]))
def rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS:"): return int(l.split()[1]) / 1024
    except OSError:
        pass
    return 0.0
def TH(cfg):
    return "1" if cfg.endswith("_t1") else "4"
STDERR_TAIL = 60
def run(cfg, seed, mps, tl):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = TH(cfg); env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
    t0 = time.time(); peak = 0.0
    errf = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", TH(cfg)],
                          cwd=WT, env=env, stdout=subprocess.PIPE, stderr=errf, text=True)
    while pr.poll() is None:
        peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
        if time.time() - t0 > tl + 300: pr.kill(); break
    out, _ = pr.communicate()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
    errf.seek(0)
    lines = errf.read().splitlines()
    errf.close()
    if str(res.get("status")) == "not_solved" or str(res.get("status")).startswith("crash"):
        res["stderr_tail"] = lines[-STDERR_TAIL:]
    blk = [l[:400] for l in lines if "BLOCKLNS" in l][-12:]
    tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    obj = res.get("objective")
    # 履歴の値は最小化形。最大化の問題は最後の目的値と符号を合わせる (rel240c と同じ)
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    return res, blk, round(peak), round(time.time() - t0, 1)
for p, cfg, seed, tl in mine:
    if (p, cfg, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "result": {"status": "fetch_error", "error": str(err)[:200]}}) + "\n")
        continue
    res, blk, peak, wall = run(cfg, seed, mps, tl)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "blk": blk, "max_rss_mb": peak, "wall": wall, "shard": k,
                            "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), res.get("objective"), peak, flush=True)
