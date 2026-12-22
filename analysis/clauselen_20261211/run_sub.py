"""run.py の写しに、追試 (HEAD5 2026-12-22) のための 2 つの環境変数を足したもの。使い方は run.py と同じ:
    CL_PROBS=noswot,bnatt500 CL_OUT=res_lp1x.jsonl python3 analysis/clauselen_20261211/run_sub.py lp1 4 5 6 7 8 9 10
- CL_PROBS: 組の問題をこの並びに絞る (未指定なら組のまま)。
- CL_OUT: 結果のファイル名 (この置き場の中)。未指定なら res_<組>.jsonl。
以下は run.py の説明。
CLAUSELEN (HEAD5 の依頼 2026-12-11、利用者の承認): LCG と木のあいだで渡す節の長さを成果/手間で選ぶ試作 `ENOMOTO_MIP_CLAUSELEN=lt` を測る。
python analysis/clauselen_20261211/run.py <組> [種 ...]   (組 = lp1 | lp4 | p1 | p4、種の既定は 1 2 3)
- 腕: def (既定)、lt (`ENOMOTO_MIP_CLAUSELEN=lt`)。
- 組: lp1・lp4 = analysis/lcgproof_20261207/picked.json の 19 問 × 1T・4T × 300 秒、p1・p4 = P58 × 1T・4T × 60 秒。
- OPENBLAS_NUM_THREADS=1 を付けて回す (HEAD5 の 12-11 の注意: numpy の OpenBLAS の待ちのスレッドが芯を取り合う)。
- どの腕にも診断 ENOMOTO_MIP_LCGHARM=1 (解き方は変えない。木の 0 番のスレッドで LCG の節が使われた数を出す) を足す。
- 結果は res_<組>.jsonl。同じ (問題, 腕, スレッド, 種) の行は飛ばす (止まっても同じコマンドで続きから)。ログは logs/ (コミットしない)。
- 始めに、import される enomoto_solver がこの作業木の中のものか、src にコミットしていない変更がないかを確かめる。"""
import gzip, json, os, random, re, resource, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
import probs  # noqa: E402

ARMS = {"def": None, "lt": "lt"}
LP = [x["problem"] for x in json.loads((WT / "analysis/lcgproof_20261207/picked.json").read_text())["picked"]]
ST = sys.argv[1]
SEEDS = [int(x) for x in sys.argv[2:]] or [1, 2, 3]
SETS = {"lp1": [(p, 1, SEEDS, 300) for p in LP], "lp4": [(p, 4, SEEDS, 300) for p in LP], "p1": [(p, 1, SEEDS, 60) for p in probs.PROBS], "p4": [(p, 4, SEEDS, 60) for p in probs.PROBS]}
JOBS = SETS[ST]
if os.environ.get("CL_PROBS"):
    _keep = os.environ["CL_PROBS"].split(",")
    JOBS = [j for p in _keep for j in JOBS if j[0] == p]
OUT = D / (os.environ.get("CL_OUT") or f"res_{ST}.jsonl")
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
_cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if not _cur.startswith(str(WT)):
    sys.exit(f"入っている enomoto_solver ({_cur}) がこの作業木のものでない")
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src"]).returncode != 0:
    sys.exit("src にコミットしていない変更がある")
SRC = subprocess.run(["git", "-C", str(WT), "log", "-1", "--format=%h", "--abbrev=9", "--", "src"], capture_output=True, text=True).stdout.strip()

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error"):
                done.add((r["problem"], r["arm"], r["threads"], r["seed"]))

PAT = re.compile(r"CLAUSELEN|^LCGTHREAD: \{|LCGHARM|MIP: literal conflicts: added|MIP: restart|LCGTHREAD: closed|MIP: LCGBANK leaves|MIP: LCGBANK:")


def run(arm, th, seed, tl, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    if ARMS[arm]: env["ENOMOTO_MIP_CLAUSELEN"] = ARMS[arm]
    env["OPENBLAS_NUM_THREADS"] = "1"
    env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_LCGHARM": "1"})
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN); t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); err = ef.read()
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    keep = [l.strip() for l in err.splitlines() if PAT.search(l)]
    res["lines"] = [l[:3000] for l in keep if not l.startswith("MIP: LCGBANK:")][-10:] + [l[:400] for l in keep if l.startswith("MIP: LCGBANK:")][-2:]
    res["cpu"] = round(r1.ru_utime - r0.ru_utime + r1.ru_stime - r0.ru_stime, 2)
    return res, err, round(time.time() - t0, 1)


for p, th, seeds, tl in JOBS:
    for seed in seeds:
        arms = list(ARMS); random.Random(f"{p}|{seed}|{th}").shuffle(arms)
        for arm in arms:
            if (p, arm, th, seed) in done: continue
            mps = rb.fetch(p, WT / ".miplib_cache")
            res, err, wall = run(arm, th, seed, tl, mps)
            with gzip.open(LOGS / f"{p}_{arm}_t{th}_s{seed}_{SRC}.log.gz", "wt") as fo: fo.write(err)
            with open(OUT, "a") as f:
                f.write(json.dumps({"set": ST, "problem": p, "arm": arm, "threads": th, "seed": seed, "tl": tl, "src": SRC, "result": res, "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
            print(ST, p, arm, th, seed, res.get("status"), res.get("objective"), res.get("time"), flush=True)
