"""run3.py の写しに、環境変数 RUN_LOGDIR があれば各回の標準エラーを <RUN_LOGDIR>/<問題>_<設定>_s<種>.log.gz に残す形を足したもの。以下は run3.py の説明。
run.py の写しに、設定ごとの読み込み先 (設定の "_PY" を PYTHONPATH にする。下書きの build を別の作業木から読むため) を足したもの。
版の確かめは分担表の build (主の作業木) についてだけ行う。下書きの腕は commit に "+draft" を付ける。以下は run.py の説明。
ROWKEEP (木の中で効いていない行を外す 3 つの判定を 1 つの物差しにまとめる試作) と既定・3 つを切った形の比べを回す (analysis/tcutpromo_20261220/run.py の写しに、全ての腕で ENOMOTO_MIP_ROWKEEP_DIAG=1 (道筋は変えない) を付け、標準エラーの MIP: ROWKEEP stats・TREEROWS・NODEROWS_ADAPT の行を result.rk・result.trows・result.nra に残す形を足したもの): python analysis/rowkeep_20261222/run.py K [分担表] [結果]。以下は元の説明 (TCUTPROMO・ROOTRECUT と既定の比べを回す (analysis/earlyheur_20261213/run.py の写しに、全ての腕で ENOMOTO_MIP_LOG=1 を付け (道筋は変えない)、標準エラーの MIP: TCUTPROMO stats・MIP: ROOTRECUT stats の行を result.tcp・result.rrc、木の中の再スタート (MIP: restart N (...)) の数を result.restarts に残す形を足したもの)。
(analysis/pset2_20261205/run.py の写しに、標準エラーの最初の PRELCG: の行 (主の求解の前処理) (ENOMOTO_MIP_PRELCG_DIAG) を result.prelcg、最後の CLSIMP: の行 (ENOMOTO_MIP_CLSIMP_DIAG、通算) を result.clsimp、LCGTHREAD: の行を result.thread に残す形を足したもの。設定の環境変数と BUILD は分担表 (plan.py が作る shards.json) から読む)。
- 分担表の K 番目の [問題, 設定, 種, 上限, 集合] を順に解き、res_sK.jsonl (既定) に 1 行ずつ足す。各行に集合 (g・guard)・commit・機械を書く。
- 止めても同じコマンドで続きから回る (同じ (問題, 設定, 種) の行があれば飛ばす)。crash・取得失敗の行は次の回にやり直す。
  ただし外から -9 で殺された crash (台のメモリ不足の OOM) が 2 回そろった回は crash で確定し、やり直さない。
- ソルバーは同時に 1 つ (4 スレッドの回は 4 コアを使うので、ほかの計測と並べない)。上限 + 300 秒を過ぎたら打ち切って killed とする。
- 名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
- 暫定解の履歴を行の result.trace ([[秒, 値], ...]) に残す (診断 ENOMOTO_MIP_TRACE_INC、道筋は変えない)。PI に使う (summ.py)。
- 問題のファイルは scripts/run_miplib_benchmark.py の fetch で取る。
- 始めに、入っている enomoto_solver のチェックアウトの src・Cargo.* が分担表の build と同じかを確かめ、違えば止まる (全分担を同じ src で回すため)。)"""
import json, os, subprocess, sys, tempfile, time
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


def TH(cfg):
    return "1" if cfg.endswith("_t1") else "4"


def run(cfg, seed, mps, tl):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update({kk: v for kk, v in CFGS[cfg].items() if kk != "_PY"})
    if "_PY" in CFGS[cfg]: env["PYTHONPATH"] = CFGS[cfg]["_PY"]
    env["ENOMOTO_MIP_THREADS"] = TH(cfg); env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
    env["ENOMOTO_MIP_LOG"] = "1"
    env["ENOMOTO_MIP_ROWKEEP_DIAG"] = "1"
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
        if os.environ.get("RUN_LOGDIR"):
            import gzip
            Path(os.environ["RUN_LOGDIR"]).mkdir(parents=True, exist_ok=True)
            with gzip.open(Path(os.environ["RUN_LOGDIR"]) / f"{mps.name.split('.')[0]}_{cfg}_s{seed}.log.gz", "wt") as g: g.writelines(lines)
        tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
        th = [l for l in lines if l.startswith("LCGTHREAD: {")]
        thread = json.loads(th[-1].split(" ", 1)[1]) if th else None
        pl = [l for l in lines if l.startswith("PRELCG: {")]
        share = json.loads(pl[0].split(" ", 1)[1]) if pl else None
        cs = [l for l in lines if l.startswith("CLSIMP: {")]
        clsimp = json.loads(cs[-1].split(" ", 1)[1]) if cs else None
        # 木の中の再スタートの判定 (主の求解の TRSTAT: due ... guard pass/stop の行)。多すぎるときは先頭 40 行
        trstat = [l.strip()[:600] for l in lines if l.startswith("TRSTAT: due")][:40]
        # SUBLCG の腕ごとの数え (外側の求解の終わりの 1 行ずつ)
        sublcg = [l.strip() for l in lines if l.startswith("SUBLCG summary")]
        # EARLYHEUR の行 (根の LP の前の軽い発見法。外側の求解ごとに 1 行)
        early = [l.strip() for l in lines if l.startswith("EARLYHEUR:")][:10]
        # TCUTPROMO・ROOTRECUT の数え (主の求解の終わりの行。4 スレッドは主のスレッドの分だけ)
        tcp = [l.strip() for l in lines if l.startswith("MIP: TCUTPROMO stats")][-3:]
        rrc = [l.strip() for l in lines if l.startswith("MIP: ROOTRECUT stats")][-3:]
        # ROWKEEP の数え (診断を含む)・TREEROWS の a・NODEROWS_ADAPT の外した行と戻った行
        rk = [l.strip() for l in lines if l.startswith("MIP: ROWKEEP stats")][-3:]
        trows = [l.strip()[:600] for l in lines if l.startswith("MIP: TREEROWS (tid")][-3:]
        nra = [l.strip()[:600] for l in lines if l.startswith("MIP: node rows adapt") or l.startswith("MIP: NODEROWS_ADAPT u")][-4:]
        restarts = sum(1 for l in lines if l.startswith("MIP: restart ") and "integer columns newly fixed" in l)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    obj = res.get("objective")
    # 履歴の値は最小化形。最大化の問題は最後の目的値と符号を合わせる (analysis/rel240_20261202/run.py と同じ)
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    res["thread"] = thread
    res["prelcg"] = share
    res["clsimp"] = clsimp
    res["trstat"] = trstat
    res["sublcg"] = sublcg
    res["early"] = early
    res["tcp"] = tcp
    res["rrc"] = rrc
    res["restarts"] = restarts
    res["rk"] = rk
    res["trows"] = trows
    res["nra"] = nra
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
                            "nproc": os.cpu_count(), "cpu": CPU, "commit": COMMIT + ("+draft" if "es_draft" in CFGS[cfg].get("_PY", "") else ""), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), peak, flush=True)
