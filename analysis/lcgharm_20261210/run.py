"""LCGHARM (HEAD5 の依頼 2026-12-10、利用者の承認): LCG を切ると速くなる問題で、LCG の時間・CPU・成果・役の入れ替えを腕ごとに並べる。
python analysis/lcgharm_20261210/run.py [問題,... スレッド,... 種,...]   (引数なしは下の 7 問・4T と 1T・種 1〜3)
- 問題は analysis/nolcg_20261209 で nolcg が速かった 7 問。腕は def・nolcg・nolin・nothr (中身は nolcg の run.py と同じ)。1T・4T、種 1〜3、60 秒。
- どの腕にも診断 ENOMOTO_MIP_LCGHARM=1 を足す (解き方は変えない。役の入れ替えの時刻と、木で LCG の節が使われた数を出す)。
- 子の CPU 秒 (user・sys) を resource.getrusage(RUSAGE_CHILDREN) の差で測る (4 コアの台で、4T のとき CPU を取り合っているかを見る)。
- 結果は res.jsonl。同じ (問題, 腕, スレッド, 種, 版) の行があれば飛ばす。ログは logs/ (コミットしない)。"""
import gzip, json, os, random, re, resource, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

NOLCG = {"ENOMOTO_MIP_LCGTHREAD": "0", "ENOMOTO_MIP_LCGBANK": "0", "ENOMOTO_MIP_LCGBANK_FIX": "0", "ENOMOTO_MIP_LCGCONT": "0", "ENOMOTO_MIP_LINLEARN": "0"}
ARMS = {"def": {}, "nolcg": NOLCG, "nolin": {"ENOMOTO_MIP_LINLEARN": "0"}, "nothr": {"ENOMOTO_MIP_LCGTHREAD": "0"}}
PROBS = ["timtab1", "qnet1", "10teams", "neos5", "h80x6320d", "neos-911970", "rout"]
TL = 60
OUT = D / "res.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
SRC = subprocess.run(["git", "-C", str(WT), "log", "-1", "--format=%h", "--", "src"], capture_output=True, text=True).stdout.strip()[:9]
if subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src"]).returncode != 0:
    sys.exit("src にコミットしていない変更がある")

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error"):
                done.add((r["problem"], r["arm"], r["threads"], r["seed"], r["src"]))

PAT = re.compile(r"^LCGTHREAD: \{|LCGHARM|MIP: LCGBANK|MIP: LCG: |MIP: literal conflicts: added|MIP: tree search threads:|MIP: restart|LCGTHREAD: closed")


def run(arm, th, seed, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm]); env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_LCGHARM": "1"})
    r0 = resource.getrusage(resource.RUSAGE_CHILDREN); t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > TL + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); err = ef.read()
    r1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    keep = [l.strip() for l in err.splitlines() if PAT.search(l)]
    res["n_lcg_calls"] = sum(1 for l in keep if l.startswith("MIP: LCG: "))
    res["lines"] = [l[:4000] for l in keep if not l.startswith("MIP: LCG: ") and not l.startswith("MIP: LCGBANK")][-30:] + [l[:600] for l in keep if l.startswith("MIP: LCGBANK")][-6:]
    res["cpu_user"] = round(r1.ru_utime - r0.ru_utime, 2); res["cpu_sys"] = round(r1.ru_stime - r0.ru_stime, 2)
    return res, err, round(time.time() - t0, 1)


if len(sys.argv) > 1:
    PROBS = sys.argv[1].split(","); THS = [int(x) for x in sys.argv[2].split(",")]; SEEDS = [int(x) for x in sys.argv[3].split(",")]
else:
    THS = [4, 1]; SEEDS = [1, 2, 3]
for th in THS:
    for p in PROBS:
        for seed in SEEDS:
            arms = list(ARMS); random.Random(f"{p}|{seed}|{th}").shuffle(arms)
            for arm in arms:
                if (p, arm, th, seed, SRC) in done: continue
                mps = rb.fetch(p, WT / ".miplib_cache")
                res, err, wall = run(arm, th, seed, mps)
                with gzip.open(LOGS / f"{p}_{arm}_t{th}_s{seed}_{SRC}.log.gz", "wt") as fo: fo.write(err)
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": p, "arm": arm, "threads": th, "seed": seed, "tl": TL, "src": SRC, "result": res, "wall": wall, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
                print(p, arm, th, seed, res.get("status"), res.get("objective"), res.get("time"), res["cpu_user"], flush=True)
