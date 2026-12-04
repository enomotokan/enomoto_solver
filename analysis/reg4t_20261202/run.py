"""reg4t: analysis/rel240_20261202/run.py の写し (分担・takeover・--tail を外し、計測の worktree を REG_WT で渡す形にした)。
python analysis/reg4t_20261202/run.py PLAN.json OUT.jsonl (PLAN の "runs" の (問題, 設定, 種, 秒) を順に解き OUT に足す)。
REG_WT: 計測の worktree (台本・.miplib_cache・.v021env・pip install -e . した版)。既定はこのチェックアウト。
以下は元の説明: rel240 の分担を回す (analysis/combo3_20261126/s2/run.py の写し。組を 3 設定にし、v021 を別の venv の python で動かす):
python analysis/rel240_20261202/run.py K (shards.json の K 番目の (問題, 設定, 種, 秒) を順に解き、res_sK.jsonl に足す)。
止めても同じコマンドで続きから回る (同じ (問題, 設定, 種) の行があれば飛ばす。crash・取得失敗の行は次の回にやり直す。
ただし外から -9 で殺された crash (台のメモリ不足の OOM) が 2 回そろった回は、crash で確定してやり直さない)。
ソルバーは同時に 1 つ (4 スレッドの回は 4 コアを使うので、ほかの計測と並べない)。上限 + 300 秒を過ぎたら打ち切って killed とする。
設定は cfg.py。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
- v021 は `<repo>/.v021env/bin/python` (scripts/setup_pypi.sh 0.2.1 <wheel> で作る) で同じ worker を動かす。始めに版が 0.2.1 かを確かめ、
  違えば止まる。PYTHONPATH は外す (今の版の python/ を読ませない)。
- def・cand はこの python (pip install -e . した今の版)。
- 暫定解の履歴を行の result.trace ([[秒, 値], ...]、秒は求解の呼び出しの始まりから) に残す (ENOMOTO_MIP_TRACE_INC、def・cand だけ。v021 は空)。

分担の組み替え: takeover.json に {"K": N} があれば、分担 K の終わりの N 組 (3 設定で 1 組) を手伝いに渡す。
- 持ち主 (run.py K): 渡した N 組を回さない。takeover.json は始めるときに読む (書き換えたら、取り込んでから同じコマンドで回し直す)。
- 手伝い (run.py K --tail): 渡された N 組だけを、終わりの組から逆順に res_sK_tail.jsonl に足す。止めても同じコマンドで続きから回る。"""
import json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = Path(os.environ.get("REG_WT", D.parents[1])).resolve()
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
from cfg import CFGS  # noqa: E402
TAIL = False; RETAKE = None; k = -1
mine = [tuple(x) for x in json.loads(Path(sys.argv[1]).read_text())["runs"]]
OUT = Path(sys.argv[2])
V021 = WT / ".v021env/bin/python"
# 配る作り (scripts/build_dist_wheel.sh、LTO + PGO + dual) の今の版: 設定の名の頭が dist なら `<WT>/.distenv` の python で解く
DIST = WT / ".distenv/bin/python"
KEEP = os.environ.get("REG_KEEP")


def env_base(cfg):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    if cfg.startswith(("v021", "dist")):
        env.pop("PYTHONPATH", None)
    return env


def version(py, cfg):
    r = subprocess.run([str(py), "-c", "import importlib.metadata as m, enomoto_solver as e; print(m.version('enomoto-solver'), e.__file__)"],
                       capture_output=True, text=True, env=env_base(cfg), cwd="/")
    return r.stdout.strip()


VER = {"v021": version(V021, "v021") if V021.exists() else "", "cur": version(sys.executable, "def"),
       "dist": version(DIST, "dist") if DIST.exists() else ""}
DISTVER = "dist-" + os.environ.get("REG_DIST_SRC", "?")  # 配る作りの元の src (README に書く)
if any(c.startswith("dist") for _, c, _, _ in mine) and ".distenv" not in VER["dist"]:
    sys.exit(f"配る作りの venv がない ({DIST}: {VER['dist']!r})")
# 今の版は pyproject の版の名前が 0.2.1 のままなので、入れた enomoto_solver のあるチェックアウトのコミットで記録する
_cur = VER["cur"].split(" ", 1)[-1]
CUR = "cur-" + subprocess.run(["git", "-C", str(Path(_cur).parent), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
if ".v021env" in _cur:
    sys.exit(f"今の版の python が 0.2.1 の venv を読んでいる ({_cur})")
if any(c.startswith("v021") for _, c, _, _ in mine) and not (VER["v021"].startswith("0.2.1 ") and ".v021env" in VER["v021"]):
    sys.exit(f"v021 の venv が 0.2.1 でない ({V021}: {VER['v021']!r})。sh scripts/setup_pypi.sh 0.2.1 <wheel> で作る (README)")
print("版:", VER, CUR, flush=True)
done = set()
oom = {}  # 外から -9 で殺された crash (台のメモリ不足の OOM) の回数。2 回そろった回は crash で確定し、やり直さない
# 持ち主と手伝いの両方の行を見る (渡す前に持ち主が回した組・渡した後で手伝いが回した組を、もう一度回さない)。
# 取り直し (--retake) では取り直しの出力だけを見る (元の行を済みと見なすと何も回らない。FMjE の指摘、square47)
for F in {OUT}:
    if not F.exists(): continue
    for l in F.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l); key = (r["problem"], r["cfg"], r["seed"])
        if r["result"].get("status") not in ("crash", "fetch_error"):
            done.add(key)
        elif r["result"].get("status") == "crash" and r["result"].get("returncode") == -9:
            oom[key] = oom.get(key, 0) + 1
            if oom[key] >= 2: done.add(key)
try:
    COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
except Exception:  # noqa: BLE001
    COMMIT = None
# 機械の記録: /proc/cpuinfo の model name と、台のメモリ (GB)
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
    env = env_base(cfg)
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = TH(cfg); env["ENOMOTO_T_MIP_SEED"] = str(seed)
    # 暫定解の履歴 (primal integral 用): 診断 `ENOMOTO_MIP_TRACE_INC` (src/mip/mod.rs の record_incumbent。求解の道筋は変えない、
    # analysis/cpsat_20261202) の stderr の `MIP-INC 秒 値` 行。0.2.1 にはこの診断がないので v021 の履歴は空
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
    # REG_KEEP=正規表現: ENOMOTO_MIP_LOG=1 (ログだけ、道筋は変えない) で解き、合う stderr の行を result.keep に残す (例 REG_KEEP='locks: fixing rate')。
    # 0.2.1 も同じログの環境変数を読むかは確かめていない (残る行がなければ空)
    if KEEP: env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_MIP_MEMGUARD_LOG"] = "1"  # 見張りの段の行 (MEMGUARD:) も出す
    py = str(V021) if cfg.startswith("v021") else str(DIST) if cfg.startswith("dist") else sys.executable
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:  # stderr はファイルへ (パイプが詰まらないように)
        pr = subprocess.Popen([py, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", TH(cfg)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0)
        lines = ef.readlines()
        tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
        keep = [l.rstrip("\n")[:300] for l in lines if KEEP and re.search(KEEP, l)][:200]
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    obj = res.get("objective")
    # 履歴の値は最小化形。最大化の問題は最後の目的値と符号を合わせる (analysis/cpsat_20261202/worker.py と同じ)
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    if KEEP: res["keep"] = keep
    return res, round(peak), round(time.time() - t0, 1)


for p, cfg, seed, tl in mine:
    if (p, cfg, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": {"status": "fetch_error", "error": str(err)[:200]}, "shard": k}) + "\n")
        continue
    res, peak, wall = run(cfg, seed, mps, tl)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "max_rss_mb": peak, "wall": wall, "shard": k, "tail": TAIL,
                            "nproc": os.cpu_count(), "cpu": CPU, "commit": COMMIT, "ver": "pypi-0.2.1" if cfg.startswith("v021") else DISTVER if cfg.startswith("dist") else CUR,
                            "at": time.strftime("%m-%d %H:%M:%S"), **({"retake": RETAKE} if RETAKE else {})}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), peak, flush=True)
