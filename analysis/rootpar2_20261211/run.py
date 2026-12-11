"""ROOTPAR2 の計測: python analysis/rootpar2_20261211/run.py K [分担表] [結果] (analysis/parscale_20261211/run.py の写し。診断 ENOMOTO_MIP_ROOTCPU_DIAG の ROOTCPU 行も残し、OPENBLAS_NUM_THREADS=1 で回す)
- 1T と 4T の同じ求解を、診断 `ENOMOTO_PROF_TREE_PAR=1` (木のスレッドごとの待ち・錠・眠り・同期・ノード数の内訳。数えるだけで解き方は変えない) と
  `ENOMOTO_MIP_LOG=1` で回し、内訳の行 (TREEPAR・TRSTAT・LCGTHREAD・木のスレッドの受け渡し・TICKS・終わりのノードの行) を result.lcg.lines に残す。
- 分担表 (plan.py が作る shards.json) の K 番目の [問題, 設定, 種, 上限, 集合] を順に解き、res_sK.jsonl に 1 行ずつ足す。止めても同じコマンドで続きから回る。
- 始めに、入っている enomoto_solver の src・Cargo.* が分担表の build と同じかを確かめ、違えば止まる。ソルバーは同時に 1 つ。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
k = int(sys.argv[1])
SH = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "shards.json"
_plan = json.loads(SH.read_text())
mine, CFGS, BUILD = _plan["shards"][k], _plan["cfgs"], _plan["build"]
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else D / f"res_s{k}.jsonl"

# 入っている enomoto_solver の場所とそのチェックアウトのコミット (分担表を作ったときの BUILD と同じ src でなければ止まる)
_r = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/",
                    env={kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")})
_pkg = Path(_r.stdout.strip()).parent
COMMIT = subprocess.run(["git", "-C", str(_pkg), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
_dirty = subprocess.run(["git", "-C", str(_pkg), "status", "--porcelain", "--untracked-files=no", "--", ":/src", ":/Cargo.toml", ":/Cargo.lock"],
                        capture_output=True, text=True).stdout.strip()
# src・Cargo.* が BUILD と同じか (台本の直しのコミットに進んでいてもよい。src が違えば止まる)
_diff = subprocess.run(["git", "-C", str(_pkg), "diff", "--quiet", BUILD, "HEAD", "--", ":/src", ":/Cargo.toml", ":/Cargo.lock"]).returncode
if _diff != 0 or _dirty:
    sys.exit(f"入っている enomoto_solver ({_pkg}) のコミット {COMMIT} の src が 分担表の build {BUILD} と違う、または src に変更がある ({_dirty!r})。"
             f" README の手順で checkout してビルドし直してから回す")
print("版:", COMMIT, _pkg, flush=True)

done = set()
oom = {}
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l); key = (r["problem"], r.get("set"), r["cfg"], r["seed"])  # 同じ問題が G と見張りの両方にあっても分ける
        if r["result"].get("status") not in ("crash", "fetch_error"):
            done.add(key)
        elif r["result"].get("status") == "crash" and r["result"].get("returncode") == -9:
            oom[key] = oom.get(key, 0) + 1
            if oom[key] >= 2: done.add(key)


def _cpu():
    try:
        m = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
        g = int(next(l.split()[1] for l in open("/proc/meminfo") if l.startswith("MemTotal:"))) / 2**20
        return f"{m} / {g:.0f} GB"
    except Exception:  # noqa: BLE001
        return "?"
CPU = _cpu()


def rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS:"): return int(l.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


PAT = re.compile(r"^ROOTCPU: |MIP: ROOTPAR2 |MIP: SUBCAP B|^TREEPAR: |^TRSTAT: |^LCGTHREAD: \{|MIP: tree search threads:|MIP: tree search with \d+ threads|^MIP: +[0-9.]+s nodes|^MIP: TICKS|MIP: after root heuristics|MIP: solving the root LP|MIP: root LP [0-9]|MIP: cut loop done|MIP: PAR4ROLE|MIP: LCGTHREAD: started|MIP: restart|MIP: node diag|tree threads take the heuristic role|MIP: probing: PREPAR|MIP: solve returned")
PROOF = "MIP: LCGPROOF "


def pick(lines):
    """診断 LCGPROOF の行 (全部、多ければ頭と尻) と、閉じた理由・LCG の勘定の行"""
    pf = [l.strip() for l in lines if l.startswith(PROOF)]
    if len(pf) > 400: pf = pf[:100] + pf[-300:]
    keep = [l.strip()[:4000 if l.startswith(("LCGWASTE", "LCGTHREAD", "TREEPAR", "ROOTCPU")) else 900] for l in lines if PAT.search(l)]
    # 2 秒ごとの進みの行 (MIP:  Xs nodes) は最後の 3 行だけ残す (ほかの行を押し出さないように)
    prog = [i for i, l in enumerate(keep) if re.match(r"MIP: +[0-9.]+s nodes", l)]
    drop = set(prog[:-3])
    keep = [l for i, l in enumerate(keep) if i not in drop]
    dp = [l.strip()[:2000] for l in lines if l.startswith("LCGDUP: ")]
    if len(dp) > 200: dp = dp[:100] + dp[-100:]
    return {"proof": pf[:5], "lines": keep[-200:], "dup": dp}


def TH(cfg):
    return "1" if cfg.endswith("_t1") else "4"


def run(cfg, seed, mps, tl):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = TH(cfg); env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["ENOMOTO_MIP_TRACE_INC"] = "1"; env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_PROF_TREE_PAR"] = "1"; env["ENOMOTO_MIP_ROOTCPU_DIAG"] = "1"; env["OPENBLAS_NUM_THREADS"] = "1"
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:  # stderr はファイルへ (パイプが詰まらないように)
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(int(tl)) if float(tl).is_integer() else str(tl), "--threads", TH(cfg)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0)
        lines = ef.readlines()
        tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
        lcg = pick(lines)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    obj = res.get("objective")
    # 履歴の値は最小化形。最大化の問題は最後の目的値と符号を合わせる (analysis/rel240_20261202/run.py と同じ)
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    res["lcg"] = lcg
    return res, round(peak), round(time.time() - t0, 1)


for p, cfg, seed, tl, pset in mine:
    if (p, pset, cfg, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "set": pset, "cfg": cfg, "seed": seed, "tl": tl, "result": {"status": "fetch_error", "error": str(err)[:200]}, "shard": k}) + "\n")
        continue
    res, peak, wall = run(cfg, seed, mps, tl)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "set": pset, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "max_rss_mb": peak, "wall": wall, "shard": k,
                            "nproc": os.cpu_count(), "cpu": CPU, "commit": COMMIT, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), peak, flush=True)
