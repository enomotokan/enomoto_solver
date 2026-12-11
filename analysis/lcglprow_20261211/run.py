"""LCGLPROW (RCROW の文字) の計測の分担 K: python analysis/lcglprow_20261211/run.py K   (リポジトリの根で。止めても同じ命令で続きから)
- shards.json の分担 K の仕事 (組, 問題, スレッド) を順に、種ごとに腕 def・rc・rcre を続けて回す (同じ機械の同じころに並べる)。
- 結果は res_s<K>.jsonl に 1 行ずつ足す。同じ (問題, 腕, スレッド, 種) の行があれば飛ばす (crash は回し直す)。
- 1 回は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。stderr の LINLEARN_EXT の行 (外の行の入れた数・矛盾・締め・
  締め直し) を result.ext に、ログは logs/ (コミットしない) に残す。ENOMOTO_* は外してから腕の設定だけを入れる。"""
import gzip, json, os, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

BUILD = "9346eb1c9"  # 計測の版。src などが違えば止まる (作業木を git checkout BUILD -- src python Cargo.toml Cargo.lock pyproject.toml で合わせる)
if subprocess.run(["git", "diff", "--quiet", BUILD, "--", "src", "python", "Cargo.toml", "Cargo.lock", "pyproject.toml"], cwd=WT).returncode != 0:
    sys.exit(f"src が BUILD={BUILD} と違う")
CFGS = {"def": {}, "rc": {"ENOMOTO_MIP_RCROW": "1"}, "rcre": {"ENOMOTO_MIP_RCROW": "re"}}
K = int(sys.argv[1])
PL = json.loads((D / "shards.json").read_text())
OUT = D / f"res_s{K}.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if l.strip():
            r = json.loads(l)
            if r["result"].get("status") not in ("crash", "fetch_error"): done.add((r["problem"], r["cfg"], r["threads"], r["seed"]))


def run(cfg, th, seed, mps, tl):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = str(th); env["ENOMOTO_T_MIP_SEED"] = str(seed)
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
    res["ext"] = [l.strip() for l in err.splitlines() if l.startswith("LINLEARN_EXT")]
    return res, err, round(time.time() - t0, 1)


for st, p, th in PL["shards"][K]:
    S = PL["sets"][st]
    mps = rb.fetch(p, WT / ".miplib_cache")
    for seed in S["seeds"]:
        for cfg in CFGS:
            if (p, cfg, th, seed) in done: continue
            res, err, wall = run(cfg, th, seed, mps, S["tl"])
            with gzip.open(LOGS / f"{p}_{cfg}_t{th}_s{seed}.log.gz", "wt") as fo: fo.write(err)
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "set": st, "cfg": cfg, "threads": th, "seed": seed, "tl": S["tl"], "result": res, "wall": wall,
                                    "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
            print(st, p, cfg, th, seed, res.get("status"), res.get("time"), res["ext"][-1:], flush=True)
print("all-done", K)
