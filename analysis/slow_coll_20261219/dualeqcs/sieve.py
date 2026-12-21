"""coll2017 (や P58・benchmark 240 問) の全問で、ENOMOTO_MIP_DUALEQ_CS=n (数えるだけ、行は変えない) の DUALEQ の行を拾うふるい。
1T・ENOMOTO_MIP_LOG=1 で解き始め、前処理の最後の DUALEQ の行 (か前処理の終わり) が出たら止める。上限 300 秒。
出力 sieve.jsonl: problem, kcs (費用のある連続の列シングルトンの行), k (DUALEQ が等式にした行), late (DUALEQ の行が出たか), secs。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
D = Path(__file__).parent
# 引数なし: coll2017 (sieve.jsonl)。`p58`: P58 (sieve_p58.jsonl)。`b240`: MIPLIB benchmark 240 問 (sieve_b240.jsonl)
SET = sys.argv[1] if len(sys.argv) > 1 else "coll2017"
if SET == "p58":
    sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029")); import probs as _pp; probs = list(_pp.PROBS); OUT = D / "sieve_p58.jsonl"  # noqa: E401,E702
elif SET == "b240":
    probs = json.load(open(WT / "analysis/rel240e_prep_20261214/problems.json"))["all"]; OUT = D / "sieve_b240.jsonl"  # noqa: E702
else:
    probs = json.load(open(WT / "analysis/coll2017_20261219/problems.json"))["all"]; OUT = D / "sieve.jsonl"  # noqa: E702
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
env = dict(os.environ, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DUALEQ_CS="n")
for p in probs:
    if p in done: continue
    try: mps = rb.fetch(p, WT / ".miplib_cache")
    except Exception as e:  # noqa: BLE001
        with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "error": str(e)[:200]}) + "\n")
        continue
    t0 = time.time()
    pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "300", "--threads", "1"],
                          env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    r = {"problem": p, "kcs": None, "k": None, "late": False, "presolve_end": False}
    for line in pr.stderr:
        m = re.search(r"DUALEQ made (\d+) rows", line)
        if m: r["k"] = int(m.group(1)); r["late"] = True
        m = re.search(r"DUALEQ_CS=n: (\d+) rows", line)
        if m: r["kcs"] = int(m.group(1)); break
        if line.startswith("Presolve:") or "SHRINK presolve end" in line or line.startswith("Result"):
            r["presolve_end"] = True; break
    pr.kill(); pr.wait()
    r["secs"] = round(time.time() - t0, 1)
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print(r, flush=True)
