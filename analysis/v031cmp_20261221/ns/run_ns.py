"""neos6 1T・sp98ir 1T の遅れが運か本当の損かを分ける (HEAD5 2026-12-22、利用者の依頼)。リポジトリの根から:
    python3 analysis/v031cmp_20261221/ns/run_ns.py            # 種 1〜8 → res_ns.jsonl、ログ logs/
- 腕: v031 (../es_v031 = c515cc5d5a)、base (../es_tip = de6edc1eb6 の既定)、slow7 で効いた戻し腕 (先端に変数を足す)。
- 1T・600 秒。解き方は slow7/run7.py と同じ (ハーネス --worker-ours、ENOMOTO_ を外して種だけ置き、腕の変数を足す)。
- 種ごとに、問題ごとに腕を続けて解く (途中で止めても種がそろう)。止めても同じコマンドで続きから回る。計測中の印を置く。"""
import json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
ROOT = D.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
WT = {"v031": ROOT.parent / "es_v031", "tip": ROOT.parent / "es_tip"}
HASH = {"v031": "c515cc5d5a", "tip": "de6edc1eb6"}
TL = 600
ARMS = {
    "neos6": {"v031": None, "base": {}, "subcomp0": {"ENOMOTO_MIP_SUBCOMP": "0"}, "treerows0": {"ENOMOTO_MIP_TREEROWS": "0"}},
    "sp98ir": {"v031": None, "base": {}, "inffirst_p": {"ENOMOTO_MIP_PRE1T_INFFIRST": "p"},
               "objclq0_sms0": {"ENOMOTO_MIP_OBJCLQ": "0", "ENOMOTO_MIP_SMSRESTART": "0"}, "treerows0": {"ENOMOTO_MIP_TREEROWS": "0"}},
}
SEEDS = range(1, 9)
OUT = D / "res_ns.jsonl"
for k, w in WT.items():
    h = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    assert h.startswith(HASH[k]), (k, h)
    assert subprocess.run(["git", "-C", str(w), "diff", "--quiet", "HEAD", "--", "src", "python"]).returncode == 0, f"{w} に変更がある"


def env_for(prob, arm, seed):
    wt = WT["v031" if arm == "v031" else "tip"]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env["PYTHONPATH"] = str(wt / "python") + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env.update(ARMS[prob][arm] or {})
    return env, wt


for a in ("v031", "base"):
    env, wt = env_for("neos6", a, 1)
    p = subprocess.run([sys.executable, "-c", "import enomoto_solver as e; print(e.__file__)"], capture_output=True, text=True, env=env, cwd="/").stdout.strip()
    assert p.startswith(str(wt / "python") + "/"), p
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "killed"): done.add((r["problem"], r["arm"], r["seed"]))
M = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
M.write_text(f"pid {os.getpid()}\nwhat v031cmp ns → {OUT.name}\n")
try:
    mps = {p: rb.fetch(p, ROOT / ".miplib_cache") for p in ARMS}
    for seed in SEEDS:
        for prob, arms in ARMS.items():
            for arm in arms:
                if (prob, arm, seed) in done: continue
                env, wt = env_for(prob, arm, seed)
                t0 = time.time()
                log = D / "logs" / f"{prob}_{arm}_s{seed}.log"
                with open(log, "w") as ef:
                    try:
                        pr = subprocess.run([sys.executable, str(ROOT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps[prob]), "--time-limit", str(TL), "--threads", "1"],
                                            cwd="/", env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL + 300)
                        out, rc = pr.stdout, pr.returncode
                    except subprocess.TimeoutExpired:
                        out, rc = "", "killed"
                try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
                except Exception: res = {"status": "killed" if rc == "killed" else "crash", "returncode": rc}  # noqa: BLE001
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": prob, "arm": arm, "threads": 1, "seed": seed, "tl": TL, "env": arms[arm], "result": res,
                                        "wall": round(time.time() - t0, 1), "commit": HASH["v031" if arm == "v031" else "tip"], "host": socket.gethostname(), "cpu": CPU,
                                        "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
                print(prob, arm, seed, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), res.get("nodes"), flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"): M.unlink()
print("all-done")
