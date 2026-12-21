"""v031cmp で tip が遅くなった未調査の 7 問 (README 4.4 節) が neos-911970 と同じ原因 (TREEROWS の a) かを見る (HEAD5 2026-12-21)。リポジトリの根から:
    python3 analysis/v031cmp_20261221/slow7/run7.py            # 3 腕 × 種 1・2 → res7.jsonl
    python3 analysis/v031cmp_20261221/slow7/run7.py --arms8 問題 [...]  # n911/run911.py の 8 腕 × 種 1 → res7_arms8.jsonl
- 先端の作業木 (../es_tip = de6edc1eb6、v031cmp の setup.sh で作る) で解く。各問題は v031cmp で遅くなった方のスレッド数で、600 秒。
- 腕: base (既定)、treerows0 (ENOMOTO_MIP_TREEROWS=0)、tr_bc (ENOMOTO_MIP_TREEROWS=bc。a だけを外した形)。
- 解き方・環境は v031cmp の run.py と同じ (ハーネス --worker-ours、ENOMOTO_ を外して種・スレッドだけ置き、腕の変数を足す)。
- 止めても同じコマンドで続きから回る (crash・killed はやり直す)。計測中の印を置く。drop_caches は使わない。"""
import json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
WT = Path(os.environ.get("WT_TIP") or ROOT.parent / "es_tip")
TIP = "de6edc1eb6"
TL = 600
# 問題とスレッド数 (v031cmp で遅くなった方)。v031 → tip の秒は README 4.4 節
PROBS = [("30n20b8", 1), ("sp98ir", 1), ("neos6", 1), ("nh97_potential", 1), ("gen-ip054", 4), ("neos-631517", 4), ("neos-4322846-ryton", 4)]
ARMS8 = "--arms8" in sys.argv
if ARMS8:
    # n911/run911.py の 8 腕 (12-20〜21 に既定にしたものを 1 つずつ前の値に戻す)
    ARMS = {
        "base": {},
        "treerows0": {"ENOMOTO_MIP_TREEROWS": "0"},
        "depdrop_s_orb0": {"ENOMOTO_MIP_DEPDROP": "s", "ENOMOTO_MIP_SYM_OF_ORBIT_AUTO": "0"},
        "dualeqcs0": {"ENOMOTO_MIP_DUALEQ_CS": "0"},
        "subcomp0": {"ENOMOTO_MIP_SUBCOMP": "0"},
        "objpropredo0": {"ENOMOTO_MIP_OBJPROP_REDO": "0"},
        "objclq0_sms0": {"ENOMOTO_MIP_OBJCLQ": "0", "ENOMOTO_MIP_SMSRESTART": "0"},
        "inffirst_p": {"ENOMOTO_MIP_PRE1T_INFFIRST": "p"},
    }
    want = [a for a in sys.argv[1:] if a != "--arms8"]
    PROBS = [(p, th) for p, th in PROBS if p in want]
    assert PROBS and len(PROBS) == len(want), f"問題名が 7 問にない: {want}"
    SEEDS = (1,)
    OUT = D / "res7_arms8.jsonl"
else:
    ARMS = {"base": {}, "treerows0": {"ENOMOTO_MIP_TREEROWS": "0"}, "tr_bc": {"ENOMOTO_MIP_TREEROWS": "bc"}}
    SEEDS = (1, 2)
    OUT = D / "res7.jsonl"
h = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
assert h.startswith(TIP), h
assert subprocess.run(["git", "-C", str(WT), "diff", "--quiet", "HEAD", "--", "src", "python"]).returncode == 0, "es_tip に変更がある"


def env_for(arm, th, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = str(seed)
    if th > 1: env["ENOMOTO_MIP_THREADS"] = str(th)
    env.update(ARMS[arm])
    return env


p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env_for("base", 1, 1), cwd="/").stdout.strip()
assert p.startswith(str(WT / "python") + "/"), p
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"): done.add((r["problem"], r["arm"], r["seed"]))
M = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat v031cmp slow7 → {OUT.name}\n")
try:
    for prob, th in PROBS:
        mps = rb.fetch(prob, ROOT / ".miplib_cache")
        for seed in SEEDS:
            for arm in ARMS:
                if (prob, arm, seed) in done: continue
                t0 = time.time()
                with tempfile.TemporaryFile("w+") as ef:
                    try:
                        pr = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                            cwd="/", env=env_for(arm, th, seed), stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
                        out, rc = pr.stdout, pr.returncode
                    except subprocess.TimeoutExpired:
                        out, rc = "", "killed"
                try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
                except Exception: res = {"status": "killed" if rc == "killed" else "crash", "returncode": rc}  # noqa: BLE001
                res.pop("trace", None)
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": prob, "arm": arm, "threads": th, "seed": seed, "tl": TL, "env": ARMS[arm], "result": res,
                                        "wall": round(time.time() - t0, 1), "commit": h, "host": socket.gethostname(), "cpu": CPU, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
                print(prob, th, arm, seed, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
print("all-done")
