"""今の既定と LCG 全切 (nolcg) の比べ (HEAD5 の依頼 2026-12-09、利用者の承認)。1 つの分担を回す:
python analysis/nolcg_20261209/run.py <分担の番号>
- 分担表は shards.json (plan.py が作る)。仕事は {problem, th, seeds, tl, arms}。同じ (問題, スレッド数, 種, 上限) の腕は続けて回し、腕の順は (問題, 種) ごとにずらす。
- 結果は res_s<番号>.jsonl に 1 行ずつ足す。行の cfg は「腕_t スレッド数_上限秒」(例 nolcg_t4_60)。同じ (問題, cfg, 種, 版) の行があれば飛ばすので、止まっても同じコマンドで続きから回る。
- 版: 入っている enomoto_solver のチェックアウトの src・python・Cargo.*・pyproject.toml が shards.json の build と同じかを始めに確かめる (違えば止まる)。
- 1 回の求解は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。ENOMOTO_ の環境変数は全部外してから腕の印を足す。ログは logs/ (コミットしない)。
腕 (ARMS):
- def: 既定 (印なし)。
- nolcg: LCG の入口を全部切る。中身は analysis/rel240d_20261209/cfg.py の NOLCG と同じ (理由は rel240d の README 1.1 節)。
- nolin: LINLEARN だけ 0。nothr: LCGTHREAD だけ 0 (4T で専用スレッドを立てない。1T の取り分 LCGBANK は 1T でしか働かないので 4T では LCG の入口が全部止まるわけではない)。"""
import gzip, json, os, random, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

NOLCG = {"ENOMOTO_MIP_LCGTHREAD": "0", "ENOMOTO_MIP_LCGBANK": "0", "ENOMOTO_MIP_LCGBANK_FIX": "0", "ENOMOTO_MIP_LCGCONT": "0", "ENOMOTO_MIP_LINLEARN": "0"}
ARMS = {"def": {}, "nolcg": NOLCG, "nolin": {"ENOMOTO_MIP_LINLEARN": "0"}, "nothr": {"ENOMOTO_MIP_LCGTHREAD": "0"}}

PLAN = json.loads((D / "shards.json").read_text())
BUILD = PLAN["build"]
K = int(sys.argv[1])
JOBS = PLAN["shards"][K]
OUT = D / f"res_s{K}.jsonl"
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

PAT = re.compile(r"LCGTHREAD: closed at|ROOTLCG: .*closed true|^LCGTHREAD: \{|MIP: LCGBANK leaves|MIP: literal conflicts: added|MIP: restart")


def run(arm, th, seed, tl, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm]); env["ENOMOTO_MIP_THREADS"] = str(th); env["ENOMOTO_T_MIP_SEED"] = str(seed); env["ENOMOTO_MIP_LOG"] = "1"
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
    res["lcg_lines"] = [l.strip()[:400] for l in err.splitlines() if PAT.search(l)][-20:]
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
