"""rel240b → rel240c の 1T の後退の調べ (HEAD5 の依頼、2026-12-05): python analysis/regress_20261205/run_3p.py 設定 問題,... 種,... [結果]
- 設定 (CFGS): tip = 入っている版の既定、rev_all = rel240b (d19f4afa3) の後に既定になった部品を全部前の形に戻す、rev_* = 部品の組だけ戻す (README の二分探索)。
  rel240b そのものは d19f4afa3 を入れて tip で回す (行の commit で区別する)。
- 1 スレッド・600 秒。res_3p.jsonl に 1 行ずつ足す。同じ (問題, 設定, 種, commit) があれば飛ばす (止めても同じコマンドで続きから)。
- ソルバーは同時に 1 つ。上限 + 300 秒で打ち切って killed。暫定解の履歴 (ENOMOTO_MIP_TRACE_INC) を result.trace に残す。
- ENOMOTO_MIP_LOG のログは logs/<問題>_<設定>_s<種>_<commit>.log.gz に置く (コミットしない)。"""
import gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

# rel240b (d19f4afa3) の後に既定になった部品と、前の形に戻す値 (docs/improvement_history.md の 2026-12-03〜05 の節)
PARTS = {
    "depeq": {"ENOMOTO_MIP_DEPEQ_NOSTOP": "1"},
    "sms": {"ENOMOTO_MIP_SMS": "0"},
    "candp2": {"ENOMOTO_MIP_OBJSTEP_DEC": "0", "ENOMOTO_MIP_OBJINT": "hfc", "ENOMOTO_MIP_WAITPRUNE": "0", "ENOMOTO_MIP_GAP1": "u",
               "ENOMOTO_MIP_ALNS_TREE0": "0", "ENOMOTO_MIP_SUBFIX_SAME": "0", "ENOMOTO_MIP_G5SEQ_SCALE_CAP": "0", "ENOMOTO_MIP_RHBUDGET_SUB": "0",
               "ENOMOTO_MIP_VBCLQ": "e", "ENOMOTO_MIP_COMPSPLIT": "1"},
    "lsboost": {"ENOMOTO_MIP_LSBOOST": "0"},  # candp2 の o と、その後の od の両方 (rel240b は空)
    "lcgbank": {"ENOMOTO_MIP_LCGBANK": "0", "ENOMOTO_MIP_LCGBANK_FIX": "0"},
    "root4t": {"ENOMOTO_MIP_BG_DETERM_WAITCUT": "0", "ENOMOTO_MIP_PROBE_SEQ": "0", "ENOMOTO_MIP_CUTSEL_PROBE_WORK": "0"},
    "fast": {"ENOMOTO_MIP_TREEFAST": "0", "ENOMOTO_MIP_EFFFIX": "0", "ENOMOTO_T_MF_STREAM": "0", "ENOMOTO_T_MF_POOL_GROW": "0"},
}
# candp2 の中の切り分け (neos-933966 の二分探索の 3 段目): ALNS_TREE0 だけと、それを除いた 9 部品
PARTS["alns0"] = {"ENOMOTO_MIP_ALNS_TREE0": "0"}
PARTS["candp2x"] = {k: v for k, v in PARTS["candp2"].items() if k != "ENOMOTO_MIP_ALNS_TREE0"}
# 4 段目: GAP1 だけ (uw → u) と、ALNS_TREE0・GAP1 を除いた 8 部品
PARTS["gap1"] = {"ENOMOTO_MIP_GAP1": "u"}
PARTS["candp2y"] = {k: v for k, v in PARTS["candp2x"].items() if k != "ENOMOTO_MIP_GAP1"}
CFGS = {"tip": {}, "rev_all": {k: v for d in PARTS.values() for k, v in d.items()}}
for name, d in PARTS.items():
    CFGS[f"rev_{name}"] = dict(d)
# 試作 ENOMOTO_MIP_GAP1_FFADAPT (neos-933966.md の提案 1、ff_adapt.md): b = 変えなかった分枝と比べる、s = 変えるはずだったが使わなかった分枝と比べる
CFGS["ffb"] = {"ENOMOTO_MIP_GAP1_FFADAPT": "b"}
CFGS["ffs"] = {"ENOMOTO_MIP_GAP1_FFADAPT": "s"}
CFGS["ffe"] = {"ENOMOTO_MIP_GAP1_FFADAPT": "e"}  # e = 生の割合で、閉じた子が出て上回る間だけ


def cfg_env(cfg):
    """rev_a+b+c で部品の組を戻す"""
    if cfg in CFGS: return CFGS[cfg]
    assert cfg.startswith("rev_"), cfg
    env = {}
    for name in cfg[4:].split("+"): env.update(PARTS[name])
    return env


cfg = sys.argv[1]; probs = sys.argv[2].split(","); seeds = [int(s) for s in sys.argv[3].split(",")]
OUT = Path(sys.argv[4]) if len(sys.argv) > 4 else D / "res_3p.jsonl"
TL = 600
_r = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/",
                    env={k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")})
_pkg = Path(_r.stdout.strip()).parent
COMMIT = subprocess.run(["git", "-C", str(_pkg), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
# 計測用の作業木は src を別のコミットから checkout して使うので、src の中身の版を REGRESS_SRC (環境変数) で名乗る
SRC = os.environ.get("REGRESS_SRC") or COMMIT
CPU = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"): done.add((r["problem"], r["cfg"], r["seed"], r["src"]))
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)


def rss_mb(pid):
    try:
        for l in open(f"/proc/{pid}/status"):
            if l.startswith("VmRSS:"): return int(l.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


for p in probs:
    for seed in seeds:
        if (p, cfg, seed, SRC) in done: continue
        mps = rb.fetch(p, WT / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(cfg_env(cfg)); env["ENOMOTO_MIP_THREADS"] = "1"; env["ENOMOTO_T_MIP_SEED"] = str(seed)
        env["ENOMOTO_MIP_TRACE_INC"] = "1"; env["ENOMOTO_MIP_LOG"] = "1"
        t0 = time.time(); peak = 0.0; killed = False
        with tempfile.TemporaryFile("w+") as ef:
            pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"],
                                  cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
            while pr.poll() is None:
                peak = max(peak, rss_mb(pr.pid)); time.sleep(0.5)
                if time.time() - t0 > TL + 300: pr.kill(); killed = True; break
            out, _ = pr.communicate()
            ef.seek(0); err = ef.read()
        with gzip.open(LOGS / f"{p}_{cfg}_s{seed}_{SRC}.log.gz", "wt") as fo: fo.write(err)
        tr = [[float(t), float(z)] for _, t, z in (l.split() for l in err.splitlines() if l.startswith("MIP-INC ") and len(l.split()) == 3)]
        try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
        obj = res.get("objective")
        if tr and isinstance(obj, (int, float)) and abs(obj + tr[-1][1]) < abs(obj - tr[-1][1]):
            tr = [[t, -z] for t, z in tr]
        res["trace"] = tr
        with open(OUT, "a") as f:
            f.write(json.dumps({"problem": p, "cfg": cfg, "seed": seed, "src": SRC, "result": res, "max_rss_mb": round(peak), "wall": round(time.time() - t0, 1),
                                "cpu": CPU, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
        print(p, cfg, seed, SRC, res.get("status"), res.get("time"), res.get("objective"), flush=True)
