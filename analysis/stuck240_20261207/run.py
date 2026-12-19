"""stuck240 の分担を回す: python analysis/stuck240_20261207/run.py K [分担表 出力] [--retake=印]
(analysis/rel240c_20261204/run.py と analysis/bighighs_20261201/run.py を合わせたもの)。
shards.json の K 番目の (問題, 設定, 種, 秒) を順に解き、res_sK.jsonl に足す。止めても同じコマンドで続きから回る
(同じ (問題, 設定, 種) の行があれば飛ばす。crash・取得失敗の行は次の回にやり直す。外から -9 で殺された crash (台のメモリ不足) が
2 回そろった回は crash で確定)。ソルバーは同時に 1 つ。上限 + 300 秒を過ぎたら打ち切って killed とする。
- def: 入れた enomoto_solver (src などが cfg.BUILD と同じでなければ止まる)。ENOMOTO_ は外し、ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_TRACE_INC=1。
- highs: highspy 1.15.1 (版が違えば止まる)。ENOMOTO_BENCH_HIGHS_LOG=1・random_seed = 種。
- ログ (stderr と stdout) は書いている間は /home/user/stuck240_work/ に置き、終わったら gzip にして logs/問題_設定.log.gz へ
  (3 MB を超えたら最初の 4000 行と最後の 2000 行だけ)。結果の取り込みでは logs/ も `git add -f` する。
- 最大 RSS は 0.5 秒ごとに子の木全体 (worker と子) の VmRSS の和の最大。行に機械 (cpu) を残す。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
from cfg import CFGS, BUILD  # noqa: E402
RETAKE = next((x.split("=", 1)[1] for x in sys.argv if x.startswith("--retake=")), None)
argv = [x for x in sys.argv if not x.startswith("--retake=")]
k = int(argv[1])
SH = Path(argv[2]) if len(argv) > 2 else D / "shards.json"
mine = json.loads(SH.read_text())["shards"][k]
OUT = Path(argv[3]) if len(argv) > 3 else D / f"res_s{k}.jsonl"
TMP = Path("/home/user/stuck240_work"); TMP.mkdir(parents=True, exist_ok=True)
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)

# 版の確かめ
r = subprocess.run([sys.executable, "-c", "import importlib.metadata as m, enomoto_solver as e, highspy; print(m.version('highspy')); print(e.__file__)"],
                   capture_output=True, text=True, cwd="/")
HV, _cur = (r.stdout.split("\n") + ["", ""])[:2]
if HV.strip() != "1.15.1":
    sys.exit(f"highspy が 1.15.1 でない ({HV!r})。pip install highspy==1.15.1")
_g = ["git", "-C", str(Path(_cur).parent)]
if subprocess.run(_g + ["diff", "--quiet", BUILD, "--", ":/src", ":/python", ":/Cargo.toml", ":/Cargo.lock", ":/pyproject.toml"]).returncode != 0:
    sys.exit(f"入っている enomoto_solver ({_cur}) の src などが cfg.BUILD {BUILD[:9]} と違う。README の手順で作り直してから回す")
CUR = f"cur-{BUILD[:9]}"
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
print("版:", CUR, "highspy", HV, _cur, flush=True)


def _cpu():
    try:
        m = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
        g = int(next(l.split()[1] for l in open("/proc/meminfo") if l.startswith("MemTotal:"))) / 2**20
        return f"{m} / {g:.0f} GB"
    except Exception:  # noqa: BLE001
        return "?"
CPU = _cpu()

done = set(); oom = {}
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l); key = (r["problem"], r["cfg"], r["seed"])
        st = r["result"].get("status")
        if st not in ("crash", "fetch_error"): done.add(key)
        elif st == "crash" and r["result"].get("returncode") == -9:
            oom[key] = oom.get(key, 0) + 1
            if oom[key] >= 2: done.add(key)


def tree_rss(pid):
    tot = 0.0; st = [pid]
    while st:
        q = st.pop()
        try:
            for l in open(f"/proc/{q}/status"):
                if l.startswith("VmRSS:"): tot += int(l.split()[1]) / 1024
            for t in os.listdir(f"/proc/{q}/task"):
                st += [int(c) for c in open(f"/proc/{q}/task/{t}/children").read().split()]
        except OSError:
            pass
    return tot


def keep(f, name):
    b = f.read_bytes(); z = gzip.compress(b)
    if len(z) > 3 << 20:
        ls = b.decode(errors="replace").splitlines()
        z = gzip.compress(("\n".join(ls[:4000] + [f"---- {len(ls) - 6000} 行を略 ----"] + ls[-2000:]) + "\n").encode())
    (LOGS / name).write_bytes(z); f.unlink()


def run(p, cfg, seed, mps, tl):
    th = "1" if cfg.endswith("_t1") else "4"
    kind = "highs" if cfg.startswith("highs") else "ours"
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED=str(seed))
    if kind == "ours": env.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1")
    else: env.update(ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT=f"random_seed={seed}")
    logf = TMP / f"{p}_{cfg}.log"
    t0 = time.time(); peak = 0.0; killed = False
    with open(logf, "w") as lf:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{kind}", str(mps), "--time-limit", str(tl), "--threads", th],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=lf, text=True)
        while pr.poll() is None:
            peak = max(peak, tree_rss(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        lf.write(out)
    wall = round(time.time() - t0, 1)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    if kind == "ours":
        tr = [[float(a), float(b)] for _, a, b in (l.split() for l in open(logf, errors="replace") if l.startswith("MIP-INC ") and len(l.split()) == 3)]
        obj = res.get("objective")
        if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
            tr = [[t, -z] for t, z in tr]
        res["trace"] = tr
    keep(logf, f"{p}_{cfg}.log.gz")
    return res, round(peak), wall


for p, cfg, seed, tl in mine:
    if (p, cfg, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": {"status": "fetch_error", "error": str(err)[:200]}, "shard": k}) + "\n")
        continue
    res, peak, wall = run(p, cfg, seed, mps, tl)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "max_rss_mb": peak, "wall": wall, "shard": k,
                            "nproc": os.cpu_count(), "cpu": CPU, "commit": COMMIT, "ver": f"highspy-{HV.strip()}" if cfg.startswith("highs") else CUR,
                            "at": time.strftime("%m-%d %H:%M:%S"), **({"retake": RETAKE} if RETAKE else {})}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), peak, flush=True)
