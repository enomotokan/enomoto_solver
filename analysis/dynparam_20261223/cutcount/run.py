"""試作 F (HEAD5 の依頼 2026-12-23): 根の 1 ラウンドで入れるカットの本数の上限 `ENOMOTO_T_MIP_ROOT_MAX_CUTS` (50) と
平行度の上限 `ENOMOTO_T_CUTSEL_MAXPAR` (0.3) の計測。記録は analysis/dynparam_20261223/cutcount.md。
python3 analysis/dynparam_20261223/cutcount/run.py <組> [種 ...]   (種の既定は 1)
- 組は下の SETS (問題・スレッド・秒・腕)。腕の環境変数は ARMS。
- どの腕にも診断 ENOMOTO_MIP_DYNCOUNT=1 (道筋を変えない数え)・ENOMOTO_MIP_CUTSTOP_LOG=1 (根のループの止まり方の 1 行) と ENOMOTO_MIP_LOG=1 を足す。OPENBLAS_NUM_THREADS=1。
- 結果は res_<組>.jsonl。同じ (問題, 腕, スレッド, 種) の行は飛ばす (止まっても同じコマンドで続きから)。
- ログ: logs/<問題>_s<種>_t<スレッド>_<腕>.log.gz (コミットしない)。行の要約 (根のラウンドの本数・止まり方・選び方の試し・DYNCOUNT) は結果の行に入れる。
- 始めに、import される enomoto_solver がこの作業木の中のものか、src にコミットしていない変更がないかを確かめる。計測中の印を置く。"""
import gzip, json, os, random, re, resource, subprocess, sys, tempfile, time, atexit
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

ARMS = {
    "def": {},
    "mc25": {"ENOMOTO_T_MIP_ROOT_MAX_CUTS": "25"},
    "mc100": {"ENOMOTO_T_MIP_ROOT_MAX_CUTS": "100"},
    "par015": {"ENOMOTO_T_CUTSEL_MAXPAR": "0.15"},
    "par06": {"ENOMOTO_T_CUTSEL_MAXPAR": "0.6"},
}
# 選びの候補: P58 で 1T 既定が 5〜150 秒ほどで解ける問題と、根のカットが効くと記録のある問題
SCREEN = ["neos8", "misc07", "neos-827175", "neos17", "ns1116954", "rout", "neos-957323", "binkar10_1", "noswot", "mik-250-20-75-4",
          "nw04", "mzzv42z", "physiciansched6-2", "neos-860300", "h80x6320d", "qiu", "roll3000", "swath1", "eil33-2", "30n20b8",
          "mas76", "mc11", "bnatt500", "neos-2978193-inde", "neos5", "pk1", "timtab1", "neos-911970", "neos-1456979",
          "exp-1-500-5-5", "air03", "p200x1188c", "nu25-pr12", "10teams"]
PICK = json.loads((D / "pick.json").read_text())["picked"] if (D / "pick.json").exists() else []
SETS = {
    "screen": (SCREEN, 1, 300, ["def"]),
    "sw1": (PICK, 1, 300, list(ARMS)),
    "sw4": (PICK, 4, 300, list(ARMS)),
}
ST = sys.argv[1]
SEEDS = [int(x) for x in sys.argv[2:]] or [1]
PROBS, TH, TL, ARMSEL = SETS[ST]
OUT = D / f"res_{ST}.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
_cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if not _cur.startswith(str(WT)):
    sys.exit(f"入っている enomoto_solver ({_cur}) がこの作業木のものでない")
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src"]).returncode != 0:
    sys.exit("src にコミットしていない変更がある")
SRC = subprocess.run(["git", "-C", str(WT), "log", "-1", "--format=%h", "--abbrev=9"], capture_output=True, text=True).stdout.strip()
GD = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
(GD / "measuring").write_text(f"pid {os.getpid()}\nwhat cutcount {ST}\n")
atexit.register(lambda: (GD / "measuring").unlink(missing_ok=True))

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error", "killed"):
                done.add((r["problem"], r["arm"], r["threads"], r["seed"]))

RX = re.compile(r"MIP: cut round (\d+): (\d+) cuts \(of (\d+),")


def summarize(err):
    s = {"rounds": 0, "chosen": [], "cands": [], "probe": None, "cutstop": None, "dyncount": None, "widen": 0}
    for l in err.splitlines():
        if "background" in l: continue
        m = RX.search(l)
        if m:
            s["rounds"] += 1; s["chosen"].append(int(m.group(2))); s["cands"].append(int(m.group(3)))
        elif "cut selection probe (" in l:
            m = re.search(r"-> (\w+)", l); s["probe"] = m.group(1) if m else l[:200]
        elif l.startswith("CUTSTOP") or "CUTSTOP" in l[:30]:
            s["cutstop"] = l.strip()[:300]
        elif "DYNCOUNT" in l[:20]:
            s["dyncount"] = l.strip()[:1500]
        elif "cuts per round from now" in l:
            s["widen"] += 1
    return s


def run(arm, th, seed, tl, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm]); env["OPENBLAS_NUM_THREADS"] = "1"
    env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_DYNCOUNT": "1", "ENOMOTO_MIP_CUTSTOP_LOG": "1"})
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
    res["cpu"] = round(r1.ru_utime - r0.ru_utime + r1.ru_stime - r0.ru_stime, 2)
    return res, err, round(time.time() - t0, 1)


for p in PROBS:
    for seed in SEEDS:
        arms = list(ARMSEL); random.Random(f"{p}|{seed}|{TH}").shuffle(arms)
        for arm in arms:
            if (p, arm, TH, seed) in done: continue
            mps = rb.fetch(p, WT / ".miplib_cache")
            res, err, wall = run(arm, TH, seed, TL, mps)
            with gzip.open(LOGS / f"{p}_s{seed}_t{TH}_{arm}.log.gz", "wt") as f: f.write(err)
            row = {"problem": p, "seed": seed, "threads": TH, "arm": arm, "tl": TL, "env": ARMS[arm], "src": SRC,
                   "result": {k: res.get(k) for k in ("status", "objective", "bound", "nodes", "time", "root_bound", "root_lp_value", "first_solution_time", "cpu")},
                   "cut": summarize(err), "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}
            with open(OUT, "a") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(p, seed, TH, arm, res.get("status"), res.get("time"), res.get("nodes"), row["cut"]["probe"], row["cut"]["rounds"], flush=True)
print("all-done")
