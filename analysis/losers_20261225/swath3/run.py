"""losers/swath3 (HEAD5 12-25 21:53、swath3 1T の後退の切り分け) の台本。losers の run.py の写しで、印の文字だけ変えた。もとはanalysis/sidebyside_20261224/run.py の写しで、印の文字だけ変えた。drive.py から呼ぶ
以下は sidebyside の run.py の説明: python analysis/sidebyside_20261224/run.py 0
analysis/rel240f_20261223/run.py の写しに、次を足した形 (下の元の説明も同じに働く):
- 分担表 shards.json (plan.py が作る) は 1 つで、240 問を無作為の順 (種 20261224) に並べ、1 問ごとに def_t1・highs_t1・def_t4・highs_t4 の
  4 本を問題ごとに入れ替えた順で続ける。前から順に回すので、途中で止めても前からの部分が無作為な標本になる。
- 行に台の識別を足す: boot (/proc/sys/kernel/random/boot_id)、boot_at (起動の時刻 UTC)、uptime (秒)。
- 組 (1 問の 4 本) は同じ boot の行でそろえる。続きから回すとき、ある問題の 4 本が今の boot の行でそろっていなければ、
  前の boot の行は使わずに、今の boot で足りない本を回す (コンテナが作り直されて台が替わったら、その問題は 4 本とも測り直しになる)。
  4 本が前のどれかの boot でそろっている問題は飛ばす (台が途中で替わっても、組の中は同じ台)。
以下は rel240f の run.py の説明:
rel240f (240 問の測り直し、本番は analysis/rel240f_20261223。台本は analysis/rel240f_prep_20261214 の写し) の分担を回す (analysis/rel240d_20261209/run.py の写しに、次を足した形):
python analysis/rel240f_20261223/run.py K [分担表] [出力] [--no-preflight]
- 始めに scripts/preflight.sh を回し (前の版の腕があれば PREV_WT も渡す)、NG なら止まる (--no-preflight で省く。勧めない)。
- 計測の間、計測中の印 `<git dir>/measuring` (pid・何の計測か・始めた時刻) を置き、終わったら消す (scripts/push_checked.sh・
  scripts/build_checked.sh は印があり pid が生きていれば止まる)。
- 行ごとに台の識別を残す: host (ホスト名)、cpu (モデル名 / メモリ)、mhz (/proc/cpuinfo の今の値)、nproc、wt (作業木の道)、
  commit (今の版の完全なハッシュ)、solver (読み込んだソルバーの道と版)、highspy (版)。
- 前の版の腕 prev: cfg.PREV_WT の python/ を PYTHONPATH の先頭に置いて回す。始めに PREV_WT の版が cfg.PREV_BUILD で、変更がなく、
  その python/ から enomoto_solver を読むことを確かめる。
- drop_caches は呼ばない。
以下は rel240d の run.py の説明 (腕 v021・nolcg はこの cfg にはない):
rel240d (240 問の比べ直し: 既定・LCG 全切・PyPI 0.2.1・HiGHS・SCIP) の分担を回す (analysis/rel240c_20261204/run.py の写し。sms の部分を外し、
HiGHS・SCIP の腕を足した): python analysis/rel240d_20261209/run.py K [分担表] [出力]
(分担表 (既定 shards.json) の K 番目の (問題, 設定, 種, 秒) を順に解き、res_sK.jsonl に足す)。
止めても同じコマンドで続きから回る (同じ (問題, 設定, 種) の行があれば飛ばす。crash・取得失敗の行は次の回にやり直す。
ただし外から -9 で殺された crash (台のメモリ不足の OOM) が 2 回そろった回は、crash で確定してやり直さない)。
ソルバーは同時に 1 つ (4 スレッドの回は 4 コアを使うので、ほかの計測と並べない)。上限 + 300 秒を過ぎたら打ち切って killed とする。
設定は cfg.py。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
- def・nolcg: この python (pip install -e . した BUILD)。--worker-ours。
- v021: `<repo>/.v021env/bin/python` (scripts/setup_pypi.sh 0.2.1 <wheel> で作る) で --worker-ours。始めに版が 0.2.1 かを確かめ、違えば止まる。
  PYTHONPATH は外す (今の版の python/ を読ませない)。
- highs: この python の highspy で --worker-highs (threads、mip_rel_gap = 0)。始めに highspy が 1.16.1 かを確かめる (README 1.2 節)。
- scip: この python の pyscipopt で --worker-scip (逐次、limits/gap = 0、ENOMOTO_BENCH_SCIP_SEED = 種)。始めに pyscipopt が 6.3.0 かを確かめる。
- 暫定解の履歴を行の result.trace ([[秒, 値], ...]) に残す (ENOMOTO_MIP_TRACE_INC、def・nolcg だけ。ほかは空)。
- 版の確かめ: 入っている enomoto_solver のチェックアウトの src・python・Cargo.*・pyproject.toml が cfg.BUILD と同じか。
  道は ":/src" のようにリポジトリの根から書く (git -C <パッケージの場所> では "src" が python/enomoto_solver/src と読まれ、比べずに通る)。

分担の組み替え: takeover.json に {"K": N} があれば、分担 K の終わりの N 回を手伝いに渡す (rel240c と同じ)。
- 持ち主 (run.py K): 渡した N 回を回さない。手伝い (run.py K --tail): 渡された N 回だけを、終わりから問題の組ごとに逆順に res_sK_tail.jsonl に足す。
取り直し (`--retake=印`): 行に "retake": 印 を付ける。分担表と出力は引数で渡す。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]  # analysis/losers_20261225/swath3 の 3 段上が作業木の根
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
from cfg import CFGS, BUILD, KIND, PREV_BUILD, PREV_WT  # noqa: E402
import atexit, signal, socket  # noqa: E402
TAIL = "--tail" in sys.argv
NO_PREFLIGHT = "--no-preflight" in sys.argv
sys.argv = [x for x in sys.argv if x != "--no-preflight"]
RETAKE = next((x.split("=", 1)[1] for x in sys.argv if x.startswith("--retake=")), None)
argv = [x for x in sys.argv if x != "--tail" and not x.startswith("--retake=")]
k = int(argv[1])
SH = Path(argv[2]) if len(argv) > 2 else D / "shards.json"
_plan = json.loads(SH.read_text())
mine = _plan["shards"][k]
# 分担表に "build" があればそれを使う (試しの分担表 shards_try.json 用)。なければ cfg.BUILD
BUILD = _plan.get("build") or BUILD
# 分担表に "prev_build"・"prev_wt" があればそれを使う (試しの分担表用)。なければ cfg の値
PREV_BUILD = _plan.get("prev_build") or PREV_BUILD
PREV_WT = _plan.get("prev_wt") or PREV_WT
if BUILD == "PLACEHOLDER":
    sys.exit("cfg.BUILD が決まっていない (README 2 節の 1)")
TO = D / "takeover.json"
n_tail = int(json.loads(TO.read_text()).get(str(k), 0)) if TO.exists() else 0
assert n_tail <= len(mine)
if TAIL:
    assert n_tail > 0, f"takeover.json で分担 {k} の回が渡されていない"
    tail = mine[len(mine) - n_tail:]
    # 問題の組 (同じ問題の続いた回) ごとに、終わりの組から逆順に回す。組の中の順はそのまま
    groups = []
    for r in tail:
        if groups and groups[-1][0][0] == r[0]: groups[-1].append(r)
        else: groups.append([r])
    mine = [r for g in reversed(groups) for r in g]
else:
    mine = mine[:len(mine) - n_tail]
OUT = Path(argv[3]) if len(argv) > 3 else D / (f"res_s{k}_tail.jsonl" if TAIL else f"res_s{k}.jsonl")
V021 = WT / ".v021env/bin/python"
KINDS = {KIND(c) for _, c, _, _ in mine}


def env_base(cfg):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    if KIND(cfg) == "v021":
        env.pop("PYTHONPATH", None)
    if KIND(cfg) == "prev":
        env["PYTHONPATH"] = str(Path(PREV_WT) / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def pyver(py, code, cfg):
    return subprocess.run([str(py), "-c", code], capture_output=True, text=True, env=env_base(cfg), cwd="/").stdout.strip()


VER = {"cur": pyver(sys.executable, "import importlib.metadata as m, enomoto_solver as e; print(m.version('enomoto-solver'), e.__file__)", "def")}
_cur = VER["cur"].split(" ", 1)[-1]
_g = ["git", "-C", str(Path(_cur).parent)]
_paths = ["--", ":/src", ":/python", ":/Cargo.toml", ":/Cargo.lock", ":/pyproject.toml"]
if KINDS & {"def", "nolcg"}:
    if subprocess.run(_g + ["diff", "--quiet", BUILD] + _paths).returncode != 0:
        sys.exit(f"入っている enomoto_solver ({_cur}) の src などが cfg.BUILD {BUILD[:9]} と違う (作業木の変更も含む)。README の手順で作り直してから回す")
    if ".v021env" in _cur:
        sys.exit(f"今の版の python が 0.2.1 の venv を読んでいる ({_cur})")
CUR = f"cur-{BUILD[:9]}"
if "v021" in KINDS:
    VER["v021"] = pyver(V021, "import importlib.metadata as m, enomoto_solver as e; print(m.version('enomoto-solver'), e.__file__)", "v021") if V021.exists() else ""
    if not (VER["v021"].startswith("0.2.1 ") and ".v021env" in VER["v021"]):
        sys.exit(f"v021 の venv が 0.2.1 でない ({V021}: {VER['v021']!r})。sh scripts/setup_pypi.sh 0.2.1 <wheel> で作る (README)")
if "highs" in KINDS:
    VER["highs"] = pyver(sys.executable, "import importlib.metadata as m; print(m.version('highspy'))", "highs")
    if VER["highs"] != "1.16.1":
        sys.exit(f"highspy が 1.16.1 でない ({VER['highs']!r})。pip install highspy==1.16.1 でそろえる (README 1.2 節)")
if "scip" in KINDS:
    VER["scip"] = pyver(sys.executable, "import pyscipopt as s; m = s.Model(); print(s.__version__, f'{m.getMajorVersion()}.{m.getMinorVersion()}.{m.getTechVersion()}')", "scip")
    if VER["scip"] != "6.3.0 10.0.2":
        sys.exit(f"pyscipopt・SCIP が 6.3.0・10.0.2 でない ({VER['scip']!r})")
if "prev" in KINDS:
    if "PLACEHOLDER" in (PREV_BUILD, PREV_WT):
        sys.exit("cfg.PREV_BUILD・cfg.PREV_WT が決まっていない (README 2 節)")
    _pg = ["git", "-C", PREV_WT]
    _ph = subprocess.run(_pg + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if not _ph.startswith(PREV_BUILD[:9]) or subprocess.run(_pg + ["diff", "--quiet", "HEAD"] + _paths).returncode != 0:
        sys.exit(f"前の版の作業木 {PREV_WT} が cfg.PREV_BUILD {PREV_BUILD[:9]} でない ({_ph[:9]}) か、変更がある")
    VER["prev"] = pyver(sys.executable, "import importlib.metadata as m, enomoto_solver as e; print(m.version('enomoto-solver'), e.__file__)", "prev_t1")
    if not VER["prev"].split(" ", 1)[-1].startswith(str(Path(PREV_WT) / "python")):
        sys.exit(f"prev の腕が前の版の作業木の python/ を読んでいない ({VER['prev']!r})")
print("版:", VER, CUR, flush=True)
SOLVER_VER = {"def": CUR, "nolcg": CUR, "prev": f"prev-{str(PREV_BUILD)[:9]}", "v021": "pypi-0.2.1", "highs": f"highspy-{VER.get('highs')}", "scip": f"pyscipopt-{VER.get('scip', '').replace(' ', '-scip-')}"}
def _boot():
    try: bid = open("/proc/sys/kernel/random/boot_id").read().strip()
    except OSError: bid = "?"
    try: up = float(open("/proc/uptime").read().split()[0])
    except OSError: up = None
    return bid, up
BOOT, _up0 = _boot()
BOOT_AT = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - _up0)) if _up0 is not None else "?"
print(f"boot {BOOT} 起動 {BOOT_AT} UTC", flush=True)
NCFG = len({c for _, c, _, _ in mine})
rows_by = {}  # (問題, 種) → {boot: {cfg}}
oom = {}
for F in ({OUT} if RETAKE else {OUT, D / f"res_s{k}.jsonl"}):
    if not F.exists(): continue
    for l in F.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l); key = (r["problem"], r["cfg"], r["seed"])
        ok = r["result"].get("status") not in ("crash", "fetch_error")
        if not ok and r["result"].get("status") == "crash" and r["result"].get("returncode") == -9:
            oom[(key, r.get("boot"))] = oom.get((key, r.get("boot")), 0) + 1
            ok = oom[(key, r.get("boot"))] >= 2
        if ok: rows_by.setdefault((r["problem"], r["seed"]), {}).setdefault(r.get("boot"), set()).add(r["cfg"])
done = set()
for (p, seed), bb in rows_by.items():
    full = [b for b, cs in bb.items() if len(cs) >= NCFG]
    if full:
        done |= {(p, c, seed) for c in bb[full[0]]}
    elif BOOT in bb:
        done |= {(p, c, seed) for c in bb[BOOT]}
COMMIT = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
HOST = socket.gethostname()
HSV = pyver(sys.executable, "import importlib.metadata as m; print(m.version('highspy'))", "highs")


def _mhz():
    try:
        return float(next(l.split(":", 1)[1] for l in open("/proc/cpuinfo") if l.startswith("cpu MHz")))
    except Exception:  # noqa: BLE001
        return None


# 計測の前の確かめ (scripts/preflight.sh)。NG なら止まる
if not NO_PREFLIGHT:
    pf = subprocess.run(["bash", str(WT / "scripts/preflight.sh")] + ([PREV_WT] if "prev" in KINDS else []), capture_output=True, text=True, cwd=WT)
    print(pf.stdout, flush=True)
    if pf.returncode != 0:
        sys.exit("preflight が NG なので回さない (上の NG の行を直す)")
# 計測中の印 (push_checked・build_checked が見る)。終わったら消す
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat losers swath3 分担 {k} ({SH.name} → {OUT.name})\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
def _unmark(*_):
    try:
        if MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
    except OSError:
        pass
atexit.register(_unmark)
signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))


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
    kind = KIND(cfg)
    env = env_base(cfg)
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = TH(cfg); env["ENOMOTO_T_MIP_SEED"] = str(seed)
    if kind == "scip":
        env["ENOMOTO_BENCH_SCIP_SEED"] = str(seed)  # vsscip_20261117 と同じ (randomization/randomseedshift = 種)
    # 暫定解の履歴: 診断 `ENOMOTO_MIP_TRACE_INC` (道筋は変えない) の stderr の `MIP-INC 秒 値` 行。0.2.1・HiGHS・SCIP は空
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
    env["OPENBLAS_NUM_THREADS"] = "1"  # 2026-12-11 (HEAD5 の指示): 全腕で OpenBLAS のスレッドを 1 本にする (rootpar2 と同じ)
    py = str(V021) if kind == "v021" else sys.executable
    worker = {"highs": "--worker-highs", "scip": "--worker-scip"}.get(kind, "--worker-ours")
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:  # stderr はファイルへ (パイプが詰まらないように)
        pr = subprocess.Popen([py, str(WT / "scripts/run_miplib_benchmark.py"), worker, str(mps), "--time-limit", str(tl), "--threads", TH(cfg)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0)
        tr = [[float(t), float(z)] for _, t, z in (l.split() for l in ef if l.startswith("MIP-INC ") and len(l.split()) == 3)]
        # 2026-12-12 (HEAD5 の依頼、analysis/notsolved4t_20261212 の 2 節): 標準エラーの WARNING の行と、木の終わり・終わりの確かめの行を残す
        # (ran14x18 4T で、主が従の解を受け取れずに古い解・not_solved を返したのを、出たときに捕まえる)。行の数と長さは切り詰める
        ef.seek(0)
        warn = [l.rstrip()[:400] for l in ef if "WARNING" in l or l.startswith("MIP_TREE_DIAG: end of tree search")][:40]
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    obj = res.get("objective")
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    if warn:
        res["warn"] = warn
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
                            "nproc": os.cpu_count(), "cpu": CPU, "mhz": _mhz(), "host": HOST, "wt": str(WT), "commit": COMMIT, "ver": SOLVER_VER[KIND(cfg)],
                            "solver": VER.get("prev" if KIND(cfg) == "prev" else "cur") if KIND(cfg) in ("def", "prev") else VER.get(KIND(cfg)), "highspy": HSV,
                            "boot": BOOT, "boot_at": BOOT_AT, "uptime": _boot()[1], "at": time.strftime("%m-%d %H:%M:%S"), **({"retake": RETAKE} if RETAKE else {})}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), peak, flush=True)
