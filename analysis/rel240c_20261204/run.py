"""rel240c (今の既定を 240 問で PyPI 0.2.1 と比べ直す) の分担を回す (analysis/rel240b_20261203/run.py の写し。設定は v021・def。sms の部分は使わない):
python analysis/rel240c_20261204/run.py K (shards.json の K 番目の (問題, 設定, 種, 秒) を順に解き、res_sK.jsonl に足す)。
止めても同じコマンドで続きから回る (同じ (問題, 設定, 種) の行があれば飛ばす。crash・取得失敗の行は次の回にやり直す。
ただし外から -9 で殺された crash (台のメモリ不足の OOM) が 2 回そろった回は、crash で確定してやり直さない)。
ソルバーは同時に 1 つ (4 スレッドの回は 4 コアを使うので、ほかの計測と並べない)。上限 + 300 秒を過ぎたら打ち切って killed とする。
設定は cfg.py。名前が _t1 で終われば 1 スレッド、_t4 なら 4 スレッド。
- v021 は `<repo>/.v021env/bin/python` (scripts/setup_pypi.sh 0.2.1 <wheel> で作る) で同じ worker を動かす。始めに版が 0.2.1 かを確かめ、
  違えば止まる。PYTHONPATH は外す (今の版の python/ を読ませない)。
- def・sms はこの python (pip install -e . した今の版)。
- 暫定解の履歴を行の result.trace ([[秒, 値], ...]、秒は求解の呼び出しの始まりから) に残す (ENOMOTO_MIP_TRACE_INC、def・sms だけ。v021 は空)。

分担の組み替え: takeover.json に {"K": N} があれば、分担 K の終わりの N 組 (takeover は回の数) を手伝いに渡す。
- 持ち主 (run.py K): 渡した N 組を回さない。takeover.json は始めるときに読む (書き換えたら、取り込んでから同じコマンドで回し直す)。
- 手伝い (run.py K --tail): 渡された N 組だけを、終わりの組から逆順に res_sK_tail.jsonl に足す。止めても同じコマンドで続きから回る。"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
sys.path.insert(0, str(D))
import run_miplib_benchmark as rb  # noqa: E402
from cfg import CFGS, BUILD  # noqa: E402
G = 1  # takeover.json の数は回の数 (組の大きさは問題で違う: v021・def は全問、sms は SMS=p の働く問題だけ)
TAIL = "--tail" in sys.argv
# 取り直し (`--retake=印`、例 `--retake=sq47`): 行に "retake": 印 を付ける (summ.py が元の行と差し替える)。分担表と出力は引数で渡す
RETAKE = next((x.split("=", 1)[1] for x in sys.argv if x.startswith("--retake=")), None)
argv = [x for x in sys.argv if x != "--tail" and not x.startswith("--retake=")]
k = int(argv[1])
SH = Path(argv[2]) if len(argv) > 2 else D / "shards.json"
mine = json.loads(SH.read_text())["shards"][k]
TO = D / "takeover.json"
n_tail = G * int(json.loads(TO.read_text()).get(str(k), 0)) if TO.exists() else 0
assert len(mine) % G == 0 and n_tail <= len(mine)
if TAIL:
    assert n_tail > 0, f"takeover.json で分担 {k} の組が渡されていない"
    # 手伝いは終わりの組から逆順に回す (持ち主が回し直す前に渡した組へ進んでも、重なりが途中の数組で済む)。組の中の順はそのまま
    tail = mine[len(mine) - n_tail:]
    mine = [r for i in range(len(tail) - G, -1, -G) for r in tail[i:i + G]]
else:
    mine = mine[:len(mine) - n_tail]
OUT = Path(argv[3]) if len(argv) > 3 else D / (f"res_s{k}_tail.jsonl" if TAIL else f"res_s{k}.jsonl")
V021 = WT / ".v021env/bin/python"


def env_base(cfg):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    if cfg.startswith("v021"):
        env.pop("PYTHONPATH", None)
    return env


def version(py, cfg):
    r = subprocess.run([str(py), "-c", "import importlib.metadata as m, enomoto_solver as e; print(m.version('enomoto-solver'), e.__file__)"],
                       capture_output=True, text=True, env=env_base(cfg), cwd="/")
    return r.stdout.strip()


VER = {"v021": version(V021, "v021") if V021.exists() else "", "cur": version(sys.executable, "def")}
# 今の版は pyproject の版の名前が 0.2.1 のままなので、入れた enomoto_solver のあるチェックアウトのコミットで記録する
_cur = VER["cur"].split(" ", 1)[-1]
CUR = "cur-" + subprocess.run(["git", "-C", str(Path(_cur).parent), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
# 入れた enomoto_solver のチェックアウトの src・python・Cargo.*・pyproject.toml が cfg.BUILD と同じか (違えば止まる。台本の直しのコミットに進んでいてもよい)
_g = ["git", "-C", str(Path(_cur).parent)]
_paths = ["--", ":/src", ":/python", ":/Cargo.toml", ":/Cargo.lock", ":/pyproject.toml"]
if subprocess.run(_g + ["diff", "--quiet", BUILD] + _paths).returncode != 0:
    sys.exit(f"入っている enomoto_solver ({_cur}) の src などが cfg.BUILD {BUILD[:9]} と違う (作業木の変更も含む)。README の手順で作り直してから回す")
CUR = f"cur-{BUILD[:9]}"
if ".v021env" in _cur:
    sys.exit(f"今の版の python が 0.2.1 の venv を読んでいる ({_cur})")
if any(c.startswith("v021") for _, c, _, _ in mine) and not (VER["v021"].startswith("0.2.1 ") and ".v021env" in VER["v021"]):
    sys.exit(f"v021 の venv が 0.2.1 でない ({V021}: {VER['v021']!r})。sh scripts/setup_pypi.sh 0.2.1 <wheel> で作る (README)")
print("版:", VER, CUR, flush=True)
done = set()
oom = {}  # 外から -9 で殺された crash (台のメモリ不足の OOM) の回数。2 回そろった回は crash で確定し、やり直さない
# 持ち主と手伝いの両方の行を見る (渡す前に持ち主が回した組・渡した後で手伝いが回した組を、もう一度回さない)。
# 取り直し (--retake) では取り直しの出力だけを見る (元の行を済みと見なすと何も回らない。FMjE の指摘、square47)
for F in ({OUT} if RETAKE else {OUT, D / f"res_s{k}.jsonl", D / f"res_s{k}_tail.jsonl"}):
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
    py = str(V021) if cfg.startswith("v021") else sys.executable
    t0 = time.time(); peak = 0.0; killed = False
    with tempfile.TemporaryFile("w+") as ef:  # stderr はファイルへ (パイプが詰まらないように)
        pr = subprocess.Popen([py, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", TH(cfg)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0)
        tr = [[float(t), float(z)] for _, t, z in (l.split() for l in ef if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    obj = res.get("objective")
    # 履歴の値は最小化形。最大化の問題は最後の目的値と符号を合わせる (analysis/cpsat_20261202/worker.py と同じ)
    if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
        tr = [[t, -z] for t, z in tr]
    res["trace"] = tr
    return res, round(peak), round(time.time() - t0, 1)


SMS_DET = {}
# 既に書いた sms の行 (働かなかった・働いた) の検出の結果も覚える (やり直しで検出を繰り返さない)
for F in (OUT,):
    if F.exists():
        for l in F.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                if r["cfg"].startswith("sms") and "sms" in r["result"]: SMS_DET[r["problem"]] = r["result"]["sms"]


def sms_detect(mps):
    """SMS=p の検出: [[機械の数, 仕事の数, 足した位置の行の数], ...] (再スタートごと)。analysis/rel240b_20261203/scan_sms.py と同じ"""
    import re
    env = {kk: v for kk, v in os.environ.items() if not kk.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_SMS="p", ENOMOTO_MIP_DEBUG_STOP_AFTER_SYM="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1")
    try:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=1200)
        m = re.findall(r"SMS: (\d+) machines \((\d+) jobs\), (\d+) position rows", r.stderr)
    except subprocess.TimeoutExpired:
        m = []
    return [[int(x) for x in t] for t in m]


for p, cfg, seed, tl in mine:
    if (p, cfg, seed) in done: continue
    for attempt in range(5):
        try: mps = rb.fetch(p, WT / ".miplib_cache"); break
        except Exception as e: err = e; time.sleep(30)  # noqa: BLE001
    else:
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": {"status": "fetch_error", "error": str(err)[:200]}, "shard": k}) + "\n")
        continue
    # sms の回: まず SMS=p の検出だけを短く走らせ (前処理と対称性の探しの後で止める、1 スレッド)、位置の行を 1 本も足さなければ
    # new_def と同じ道 (README 2 節) なので解かずに "sms_inactive" の行を残す。検出の結果は問題ごとに覚える (1T・4T で 1 回)
    if cfg.startswith("sms"):
        if p not in SMS_DET: SMS_DET[p] = sms_detect(mps)
        if not any(t[2] > 0 for t in SMS_DET[p]):
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": {"status": "sms_inactive", "sms": SMS_DET[p]}, "shard": k,
                                    "tail": TAIL, "cpu": CPU, "commit": COMMIT, "ver": CUR, "at": time.strftime("%m-%d %H:%M:%S"),
                                    **({"retake": RETAKE} if RETAKE else {})}) + "\n")
            print(p, cfg, seed, "sms_inactive", SMS_DET[p], flush=True)
            continue
    res, peak, wall = run(cfg, seed, mps, tl)
    if cfg.startswith("sms"): res["sms"] = SMS_DET[p]
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "tl": tl, "result": res, "max_rss_mb": peak, "wall": wall, "shard": k, "tail": TAIL,
                            "nproc": os.cpu_count(), "cpu": CPU, "commit": COMMIT, "ver": "pypi-0.2.1" if cfg.startswith("v021") else CUR,
                            "at": time.strftime("%m-%d %H:%M:%S"), **({"retake": RETAKE} if RETAKE else {})}) + "\n")
    print(p, cfg, seed, res.get("status"), res.get("time"), peak, flush=True)
