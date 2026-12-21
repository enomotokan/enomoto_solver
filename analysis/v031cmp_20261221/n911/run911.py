"""neos-911970 の遅れ (0.3.1 → 先端 de6edc1eb6) の切り分け (HEAD5 2026-12-21)。リポジトリの根から:
    python3 analysis/v031cmp_20261221/n911/run911.py
- 先端の作業木 (../es_tip、v031cmp の setup.sh で作る) で、12-20〜21 に既定にしたものを 1 つずつ前の値に戻して解く。
- 1T・4T、600 秒、種 1〜3。解き方・環境は v031cmp の run.py と同じ (ハーネス --worker-ours、ENOMOTO_ を外して種・スレッドだけ置く) に、腕の変数を足す。
- 結果は同じ置き場の res911.jsonl。--tr で TREEROWS=a・b・bc・ab の 4 腕を 1T 種 1〜3 で解き res911tr.jsonl に書く。止めても同じコマンドで続きから回る。計測中の印を置く。"""
import json, os, sys, time, subprocess, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
WT = Path(os.environ.get("WT_TIP") or ROOT.parent / "es_tip")
TIP = "de6edc1eb6"
import sys as _s
TR = "--tr" in _s.argv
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
P = "neos-911970"; TL = 600
if TR:  # HEAD5 の追加 (2026-12-21): TREEROWS の文字ごとの切り分け。1T だけ
    ARMS = {f"tr_{v}": {"ENOMOTO_MIP_TREEROWS": v} for v in ("a", "b", "bc", "ab")}
OUT = D / ("res911tr.jsonl" if TR else "res911.jsonl")
h = subprocess.run(["git", "-C", str(WT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
assert h.startswith(TIP), h


def env_for(arm, th, seed):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(WT / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = str(seed)
    if th > 1: env["ENOMOTO_MIP_THREADS"] = str(th)
    env.update(ARMS[arm])
    return env


done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"): done.add((r["arm"], r["threads"], r["seed"]))
M = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat n911 → {OUT.name}\n")
mps = rb.fetch(P, ROOT / ".miplib_cache")
try:
    for seed in (1, 2, 3):
        for th in ((1,) if TR else (1, 4)):
            for arm in ARMS:
                if (arm, th, seed) in done: continue
                t0 = time.time()
                with tempfile.TemporaryFile("w+") as ef:
                    pr = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", str(th)],
                                        cwd="/", env=env_for(arm, th, seed), stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
                try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
                except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
                res.pop("trace", None)
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": P, "arm": arm, "threads": th, "seed": seed, "tl": TL, "env": ARMS[arm], "result": res, "wall": round(time.time() - t0, 1), "commit": h}) + "\n")
                print(arm, th, seed, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
print("all-done")
