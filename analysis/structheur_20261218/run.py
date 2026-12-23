"""FJLCG1T の比べ (analysis/structheur_20261218 の 9 節、HEAD5 経由の利用者の依頼): python analysis/structheur_20261218/run.py K [秒] [種] [腕,腕]
f1t_shards.json の分担 K の問題を、腕 def (既定) と f1t (ENOMOTO_MIP_FJLCG1T=1) の 1T・種 1 で、同じ問題の 2 本を続けて (同じ台で) 解き、
res_f1t_sK.jsonl に足す (止めても同じコマンドで続きから回る)。秒は既定 600。
- 始めに scripts/preflight.sh を回し、NG なら止まる。計測の間は計測中の印 `<git dir>/measuring` を置く (push_checked・build_checked が見る)。
- 行ごとに台の識別 (host・nproc・commit) と、ログの FJLCG1T・FJLCG の行を残す。drop_caches は呼ばない。
analysis/alnsarm_20261213/run.py の写し (腕・問題の組・拾う行・preflight と印を替えた)。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
import atexit, signal, socket
CFGS = {"def_t1": {}, "f1t_t1": {"ENOMOTO_MIP_FJLCG1T": "1"}, "gp_t1": {"ENOMOTO_MIP_FJLCG1T": "gp"}, "defnx_t1": {"ENOMOTO_MIP_PRBEXT": "0"}, "gpnx_t1": {"ENOMOTO_MIP_FJLCG1T": "gp", "ENOMOTO_MIP_PRBEXT": "0"}}
# 表にない腕 gp<文字>_t1 は ENOMOTO_MIP_FJLCG1T=gp<文字> (易しい問題の上乗せを減らす手直しの比べ、README 15 節)
# defnx・gpnx は def・gp に ENOMOTO_MIP_PRBEXT=0 を付けた腕 (907eee7c2 で PRBEXT が既定になり、ns1760995 で前処理が時間切れを越えて根に届かなくなったため、
# gp の直し (README 14.5) の確かめは PRBEXT を切って測る。HEAD5 の依頼 2026-12-22)
K = int(sys.argv[1])
TL = float(sys.argv[2]) if len(sys.argv) > 2 else 600.0
# 種 (既定 1)。種 2 以降は res_f1t_s{K}_seed{種}.jsonl に書く (種 1 の名前はそのまま)
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
# 腕 (既定 def_t1,f1t_t1)。gp の比べ (README 13.4) は def_t1,gp_t1 を渡し、res_gp_s{K}... に書く
ARMS = sys.argv[4].split(",") if len(sys.argv) > 4 else ["def_t1", "f1t_t1"]
PFX = "f1t" if ARMS == ["def_t1", "f1t_t1"] else "_".join(a.removesuffix("_t1") for a in ARMS if a != "def_t1")
NAME, cfgs, seeds = (f"{PFX}_s{K}" if SEED == 1 else f"{PFX}_s{K}_seed{SEED}"), ARMS, [SEED]
probs = json.loads((D / "f1t_shards.json").read_text())["shards"][K]
pf = subprocess.run(["bash", str(WT / "scripts/preflight.sh")], cwd=WT, capture_output=True, text=True)
print(pf.stdout[-1500:], flush=True)
if "preflight: OK" not in pf.stdout:
    sys.exit("preflight が NG なので回さない (上の NG の行を直す)")
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat structheur FJLCG1T 分担 {K} 種 {SEED}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError:
        pass
atexit.register(_unmark)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
# 同じ (問題, 種) の腕は続けて回す
mine = [(p, c, s, TL) for p in probs for s in seeds for c in cfgs]
k = 0
OUT = D / f"res_{NAME}.jsonl"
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
    env.update(CFGS[cfg] if cfg in CFGS else {"ENOMOTO_MIP_FJLCG1T": cfg.removesuffix("_t1")}); env["ENOMOTO_MIP_THREADS"] = TH(cfg); env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
    env["ENOMOTO_MIP_LOG"] = "1"
    # ENOMOTO_MIP_MEMCAP の上限の固定は、ALNSARM_MEMCAP_MB を付けたときだけ (種 1 の cd の測り直しでは 13300 を付けた。
    # c41018c1e の memcap_limit はページキャッシュを引いて上限を低く見積もるため。d4ae1a3be で直ったので種 2 からは付けない)。drop_caches はしない
    if os.environ.get("ALNSARM_MEMCAP_MB"):
        env["ENOMOTO_T_MIP_MEMCAP_MB"] = os.environ["ALNSARM_MEMCAP_MB"]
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
    blk = [l[:900] for l in lines if "FJLCG1T" in l or l.startswith("MIP: FJLCG (")][-6:]
    # 暫定解の出どころ (ログの "new incumbent ... [札]" の札ごとの数。腕 4 は札に RUINLM)
    src = {}
    for l in lines:
        if "new incumbent" in l and "[" in l:
            t = l.rsplit("[", 1)[1].rstrip("]")
            src[t] = src.get(t, 0) + 1
    res["incsrc"] = src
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
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "fjlcg": blk, "max_rss_mb": peak, "wall": wall, "shard": K, "host": socket.gethostname(), "commit": COMMIT,
                            "nproc": os.cpu_count(), "at": time.strftime("%H:%M:%S")}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), res.get("objective"), peak, flush=True)
