"""NODELPTS の計測 (HEAD5 の依頼 2026-12-13、利用者の承認。analysis/stronglp1_20261211/run.py の写し)。1 つの分担を回す: python analysis/nodelpts_20261211/run.py <分担の番号>
- 手本は analysis/knowbc_20261211/run.py。分担表は shards.json (plan.py が作る)。仕事は {problem, set, th, seeds, tl, arms}。
  同じ (問題, スレッド数, 種, 上限) の腕は続けて回し、腕の順は (問題, 種) ごとにずらす。
- 結果は res_s<番号>.jsonl に 1 行ずつ足す。同じ (問題, cfg, 種, 版) の行があれば飛ばすので、止まっても同じコマンドで続きから回る。
- 版: 入っている enomoto_solver のチェックアウトの src・python・Cargo.*・pyproject.toml が shards.json の build と同じかを始めに確かめる (違えば止まる)。
- 1 回の求解は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。ENOMOTO_ の環境変数は全部外してから腕の印を足す
  (ENOMOTO_MIP_LOG=1、ENOMOTO_MIP_TRACE_INC=1 で result.trace に [秒, 値] の改善の履歴)。OPENBLAS_NUM_THREADS=1。ログは logs/ (コミットしない)。`MIP: NODELPTS` の行 (段ごとの選ばれた回数の推移) を結果の nlt_lines に残す。
腕: def = 既定、nlt = ENOMOTO_MIP_NODELPTS=<shards.json の nodelpts>、fix = nlt に ENOMOTO_MIP_NODELPTS_FIX=<分担表の fix> を足したもの。"""
import gzip, json, os, random, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

# 分担表は既定で shards.json。環境変数 NLT_PLAN で別の表 (例: shards12.json) を選べる。表に "tag" があれば結果は res<tag>_s<番号>.jsonl
PLAN = json.loads((D / os.environ.get("NLT_PLAN", "shards.json")).read_text())
BUILD = PLAN["build"]
ARMS = {"def": {}, "nlt": {"ENOMOTO_MIP_NODELPTS": PLAN["nodelpts"]},
        # 比べる用: lp を一定の割合 (分担表の fix) で混ぜるだけ (Thompson sampling で選ばない)
        "fix": {"ENOMOTO_MIP_NODELPTS": PLAN["nodelpts"], "ENOMOTO_MIP_NODELPTS_FIX": str(PLAN.get("fix", ""))}}
K = int(sys.argv[1])
JOBS = PLAN["shards"][K]
OUT = D / f"res{PLAN.get('tag', '')}_s{K}.jsonl"
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)

cur = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, cwd="/").stdout.strip()
if subprocess.run(["git", "-C", str(Path(cur).parent), "diff", "--quiet", BUILD, "--", ":/src", ":/python", ":/Cargo.toml", ":/Cargo.lock", ":/pyproject.toml"]).returncode != 0:
    sys.exit(f"入っている enomoto_solver ({cur}) の src などが build {BUILD[:9]} と違う。README の手順で作り直してから回す")
SRC = BUILD[:9]
cpu = ""
try:
    cpu = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
except Exception:  # noqa: BLE001
    pass

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        # crash (例: savsched1 の memcg OOM -9) は 1 回で確定として回し直さない。fetch_error だけ回し直す
        if r["result"].get("status") != "fetch_error":
            done.add((r["problem"], r["cfg"], r["seed"], r["src"]))


def run(arm, th, seed, tl, mps):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ARMS[arm]); env["ENOMOTO_T_MIP_SEED"] = str(seed); env["ENOMOTO_MIP_LOG"] = "1"; env["OPENBLAS_NUM_THREADS"] = "1"
    # 暫定解の履歴 (primalset の summ.py の primal integral 用): 診断 `ENOMOTO_MIP_TRACE_INC` の `MIP-INC 秒 値` 行 (rel240c の run.py と同じ)
    env["ENOMOTO_MIP_TRACE_INC"] = "1"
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
    res.pop("x", None)
    res["trace"] = [[float(t), float(z)] for _, t, z in (l.split() for l in err.splitlines() if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    lines = [l.strip() for l in err.splitlines() if "NODELPTS" in l]
    res["nlt_lines"] = [l[:400] for l in lines][-120:]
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
                                    "cpu": cpu, "nproc": os.cpu_count(), "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
            print(p, cfg, seed, res.get("status"), res.get("objective"), res.get("time"), flush=True)
