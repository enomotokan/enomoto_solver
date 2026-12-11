"""ROWFOLD (行だけの色分けで畳んで対称な形の解を作る) と既定の比べ (HEAD5 の依頼 2026-12-11、利用者の承認)。1 つの分担を回す:
python analysis/rowfold_20261211/run.py <分担の番号> [分担表、既定 shards.json。段 A は shards_a.json → res_a<番号>.jsonl]
- 分担表は shards.json (plan.py が作る)。仕事は {problem, th, seeds, tl, arms, set}。同じ (問題, スレッド数, 種, 上限) の腕は続けて回し、腕の順は (問題, 種) ごとにずらす。
- 結果は res_s<番号>.jsonl に 1 行ずつ足す。行の cfg は「腕_t スレッド数_上限秒」(例 rf_t4_600)。同じ (問題, cfg, 種, 版) の行があれば飛ばすので、止まっても同じコマンドで続きから回る。
- 行の形は rel240c と同じ (result.trace に暫定解の履歴 [[秒, 値], ...]、診断 `ENOMOTO_MIP_TRACE_INC` の `MIP-INC` 行。道筋は変えない)。analysis/primalset_20261211/summ.py でそのまま読める。
- 版: 入っている enomoto_solver のチェックアウトの src・python・Cargo.*・pyproject.toml が shards.json の build と同じかを始めに確かめる (違えば止まる)。
- 1 回の求解は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。ENOMOTO_ の環境変数は全部外してから腕の印を足す。OPENBLAS_NUM_THREADS=1。ログは logs/ (コミットしない)。
腕 (ARMS):
- def: 既定 (印なし)。
- rf: ENOMOTO_MIP_ROWFOLD=1 (FJ・Local-MIP が解を出せなかったとき、行だけで畳んだ問題に軽い前処理をかけて FJ・Local-MIP を回す)。
- rfm: ENOMOTO_MIP_ROWFOLD=m (前の形: 根の LP の前に、畳んだ MIP をサブ MIP で解く)。"""
import gzip, json, os, random, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

ARMS = {"def": {}, "rf": {"ENOMOTO_MIP_ROWFOLD": "1"}, "rfm": {"ENOMOTO_MIP_ROWFOLD": "m"}}

PF = sys.argv[2] if len(sys.argv) > 2 else "shards.json"  # 段 A は shards_a.json
PLAN = json.loads((D / PF).read_text())
BUILD = PLAN["build"]
K = int(sys.argv[1])
JOBS = PLAN["shards"][K]
OUT = D / (f"res_s{K}.jsonl" if PF == "shards.json" else f"res_{PF[7:-5]}{K}.jsonl")  # shards_a.json → res_a<K>.jsonl
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)

# 版の確かめ (道は ":/src" のようにリポジトリの根から書く。rel240d の run.py と同じ)
cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if subprocess.run(["git", "-C", str(Path(cur).parent), "diff", "--quiet", BUILD, "--", ":/src", ":/python", ":/Cargo.toml", ":/Cargo.lock", ":/pyproject.toml"]).returncode != 0:
    sys.exit(f"入っている enomoto_solver ({cur}) の src などが build {BUILD[:9]} と違う。README の手順で作り直してから回す")
SRC = BUILD[:9]

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"):
            done.add((r["problem"], r["cfg"], r["seed"], r["src"]))

PAT = re.compile(r"MIP: ROWFOLD|MIP: restart")


def run(arm, th, seed, tl, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm]); env["ENOMOTO_MIP_THREADS"] = str(th); env["ENOMOTO_T_MIP_SEED"] = str(seed); env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_MIP_TRACE_INC"] = "1"; env["OPENBLAS_NUM_THREADS"] = "1"
    t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", str(th)],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > tl + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); err = ef.read()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res["rowfold_lines"] = [l.strip()[:600] for l in err.splitlines() if PAT.search(l)][-20:]
    res["trace"] = [[float(t), float(z)] for _, t, z in (l.split() for l in err.splitlines() if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    return res, err, round(time.time() - t0, 1)


for j in JOBS:
    p, th, tl = j["problem"], j["th"], j["tl"]
    for seed in j["seeds"]:
        arms = list(j["arms"]); random.Random(f"{p}|{seed}|{th}|{tl}").shuffle(arms)
        for arm in arms:
            cfg = f"{arm}_t{th}_{tl}"
            if (p, cfg, seed, SRC) in done: continue
            mps = rb.fetch(p, WT / ".miplib_cache")
            res, err, wall = run(arm, th, seed, tl, mps)
            with gzip.open(LOGS / f"{p}_{cfg}_s{seed}_{SRC}.log.gz", "wt") as fo: fo.write(err)
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "cfg": cfg, "arm": arm, "threads": th, "seed": seed, "tl": tl, "set": j["set"], "src": SRC, "result": res, "wall": wall,
                                    "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
            print(p, cfg, seed, res.get("status"), res.get("objective"), res.get("time"), flush=True)
