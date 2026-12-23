"""プロービングで連続列への含意を残す腕の P58 1T (HEAD5 の依頼 2026-12-22、README 5.8 の続き)。

使い方: python3 run_p58.py <版の作業木> [出力 jsonl] [--hand <名>] [--threads N] [--seed S] [--arms def,fn] [--range lo:hi]
- --range lo:hi (2026-12-22、HwBw が 1T 種 2 の後ろ 29 問を引き取るときに足した): P58 の並び (probs.PROBS) の添字で切り出す (Python の切り出しと同じ、hi は含まない)。
- --threads (既定 1)・--seed (既定 1)・--arms (既定 def,fn,fnvb) は 2026-12-22 HEAD5 の続きの依頼 (4T 種 1、1T 種 2) で足した。
  既定のままなら最初の 1T 種 1 の走りと同じ。4T では --threads と ENOMOTO_MIP_THREADS を N にする (rowkeep・noinc の run_t4.py と同じ)。
  1T 種 1 以外では出力 jsonl を必ず与える。handoff_p58prb.json は 1T 種 1 の走りにだけ効く。
- handoff_p58prb.json ({名: [問題, ...]}) に載った問題は既定の走りから外す。--hand <名> を付けるとその名の問題だけを回す
  (2026-12-22 HEAD5 の依頼で、後ろの未着手 5 問を Ewwj に渡した。Ewwj は res_p58prb_Ewwj.jsonl に書く)。
- 版の作業木 (例 /home/user/es_ns、ec7f03d696) の python/ と scripts/ で解く。出力の既定は res_p58prb.jsonl、ログは logs_p58prb/ に gz。
- 腕 (つまみは Eug に確かめた): def (既定、PRBSIMPLE=fcn) / fn (ENOMOTO_MIP_PRBSIMPLE=fn、c を外して連続列の変化を記録)
  / fnvb (fn + ENOMOTO_MIP_VB_IMPL=1、含意を可変上下界として根と木の分離に使う)。
- P58 (analysis/cbcimpl_20261029/probs.py) × 1T × 300 秒 × 種 1。同じ問題の 3 腕を続けて回す。打ち切り値は与えない。
- 3 腕とも ENOMOTO_MIP_LOG=1・ENOMOTO_MIP_DEBUG_SEPPROF=1 (根の implied bound カットの候補/採った数を読む)。OPENBLAS_NUM_THREADS=1。
- 行に残すもの: 結果 (状態・目的・下界・ノード・秒・根の下界・根の LP 値)、前処理の秒 (「solving the root LP」の最初の行の時刻)、
  PRELCG P の含意の数、VB_IMPL の行、SEPPROF の implbd。計測中の印 <git dir>/measuring を置く。drop_caches はしない。"""
import atexit, gzip, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
def _opt(name, default):
    if name in sys.argv:
        i = sys.argv.index(name); v = sys.argv[i + 1]; del sys.argv[i:i + 2]; return v
    return default
RANGE = _opt("--range", None); HAND = _opt("--hand", None); TH = int(_opt("--threads", "1")); SEED = int(_opt("--seed", "1")); ARMSEL = _opt("--arms", "def,fn,fnvb").split(",")
PROBSEL = _opt("--probs", None)  # --probs a,b,c (2026-12-23、Fnaw が足した): P58 のうちこの問題だけを P58 の並びで回す (fnh の種 2・3 で、種 1 のノード数が def と同じ問題を省くため)
assert (TH, SEED) == (1, 1) or len(sys.argv) > 2, "1T 種 1 以外は出力 jsonl を与える"
WT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "res_p58prb.jsonl"
LOGS = D / "logs_p58prb"; LOGS.mkdir(exist_ok=True)
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(MAIN / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
import probs  # noqa: E402
_HO = json.load(open(D / "handoff_p58prb.json")) if (TH, SEED) == (1, 1) and (D / "handoff_p58prb.json").exists() else {}
PROBS = list(_HO[HAND]) if HAND else [p for p in probs.PROBS if not any(p in v for v in _HO.values())]
if PROBSEL:
    PROBS = [p for p in probs.PROBS if p in PROBSEL.split(",")]
if RANGE:
    _lo, _hi = (int(x) if x else None for x in RANGE.split(":"))
    PROBS = [p for p in list(probs.PROBS)[_lo:_hi] if p in PROBS]
# fnh (2026-12-23、Eug が足した): fn + 試作 ENOMOTO_MIP_IBYLD=h (根で implied bound カットを HiGHS 流の選びで絞る。README 5.20)
ARMS = {"def": {}, "fn": {"ENOMOTO_MIP_PRBSIMPLE": "fn"}, "fnvb": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_VB_IMPL": "1"},
        "fnh": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "h"},
        # fnhc (2026-12-23、Eug): fn + IBYLD=hc (h の選びを相手が連続列の implied bound だけに掛ける)
        "fnhc": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "hc"}}
assert all(a in ARMS for a in ARMSEL), ARMSEL
ARMS = {a: ARMS[a] for a in ARMSEL}
TL = 300
CACHE = MAIN / ".miplib_cache"
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
dirty = subprocess.run(["git", "-C", str(WT), "status", "--porcelain", "--", "src", "python", "Cargo.toml", "Cargo.lock"], capture_output=True, text=True).stdout.strip()
assert not dirty, f"版の作業木に未コミットの変更: {dirty}"
GITDIR = Path(subprocess.run(["git", "-C", str(MAIN), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARKS = {GITDIR / "measuring", Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"}
for m in MARKS:
    m.write_text(f"pid {os.getpid()}\nwhat nodesep p58prb t{TH} s{SEED}\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")


def _unmark(*_):
    for m in MARKS:
        try:
            if m.exists() and m.read_text().startswith(f"pid {os.getpid()}\n"): m.unlink()
        except OSError: pass
atexit.register(_unmark); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = {(r["problem"], r["arm"]) for r in map(json.loads, open(OUT)) if r["result"].get("status") != "crash"} if OUT.exists() else set()
print("版", commit, "作業木", WT, "残り", sum((p, a) not in done for p in PROBS for a in ARMS), flush=True)
RE_T = re.compile(r"^\[\s*([0-9.]+)\] ")
RE_IMPL = re.compile(r"PRELCG P: probing by the LCG engine: .*?, (\d+) implied bounds")
RE_VB = re.compile(r"MIP: VB_IMPL: (\d+) variable bounds from (\d+) probing implications")
RE_SPR = re.compile(r"SEPPROF (.+?) rounds (\d+) \(ms/round\)")
RE_IB = re.compile(r" implbd ([0-9.]+)/([0-9.]+) \(face ([0-9.]+)/([0-9.]+)")

for p in PROBS:
    for arm in ARMS:
        if (p, arm) in done:
            continue
        mps = rb.fetch(p, CACHE)
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(SEED), ENOMOTO_MIP_LOG="1",
                   ENOMOTO_MIP_DEBUG_SEPPROF="1", **ARMS[arm])
        if TH > 1: env["ENOMOTO_MIP_THREADS"] = str(TH)
        t0 = time.time()
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(TH)],
                              cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        pre = None; impl = []; vb = []; spr = []; tag = None; rounds = None
        with gzip.open(LOGS / f"{p}_s{SEED}_t{TH}_{arm}.log.gz", "wt") as f:
            for l in pr.stderr:
                el = time.time() - t0
                f.write(f"[{el:8.2f}] {l}")
                if pre is None and l.startswith("MIP: solving the root LP"): pre = round(el, 2)
                m = RE_IMPL.search(l)
                if m: impl.append(int(m.group(1)))
                m = RE_VB.search(l)
                if m: vb.append([int(m.group(1)), int(m.group(2))])
                m = RE_SPR.match(l)
                if m: tag, rounds = m.group(1), int(m.group(2))
                if "cands/chosen per round:" in l and l.startswith("SEPPROF"):
                    m = RE_IB.search(l)
                    spr.append({"tag": tag, "rounds": rounds, "implbd": [float(x) for x in m.groups()] if m else None})
        out = pr.stdout.read(); pr.wait()
        js = [l for l in out.splitlines() if l.startswith("{")]
        res = json.loads(js[-1]) if js else {"status": "crash", "rc": pr.returncode}
        res.pop("x", None); res.pop("trace", None)
        row = {"problem": p, "arm": arm, "seed": SEED, "threads": TH, "tl": TL, "commit": commit, "cpu": CPU, "result": res, "presolve_s": pre,
               "implied": impl, "vb_impl": vb, "sepprof": spr, "wall": round(time.time() - t0, 1), "at": time.strftime("%m-%d %H:%M:%S")}
        with open(OUT, "a") as fo:
            fo.write(json.dumps(row) + "\n")
        print(p, arm, res.get("status"), res.get("time"), res.get("nodes"), res.get("root_bound"), pre, impl[-1:] if impl else None, vb, flush=True)
print("all-done")
