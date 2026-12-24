"""プロービングの締めを前処理で入れると、当方の根のカットの後の下界が上がるか。当方の前処理の後の問題 (i3、なければ i2) に HiGHS の前処理をかけ、
規則 15 あり (on)・なし (off) の問題を書き出し、どちらも当方で根だけ解く。直列。python3 causal.py 種,.. 問題,.."""
import json, os, re, subprocess, sys, highspy
from pathlib import Path
D = Path(__file__).resolve().parent; T = Path("/tmp/claude-0/s/626640800549/scratchpad"); WT = "/home/user/es_g5b"
def make(p, tag, off):
    f = T / f"c_{p}_{tag}.mps"
    if f.exists(): return f
    F = next(x for x in (T / f"i3_{p}.mps", T / f"i2_{p}.mps") if x.exists() and x.stat().st_size); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("presolve_rule_off", off)
    assert h.readModel(str(F)) != highspy.HighsStatus.kError; h.presolve(); g = highspy.Highs(); g.setOptionValue("output_flag", False); g.passModel(h.getPresolvedLp()); g.writeModel(str(f)); return f
def run(f, seed):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{WT}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed), ENOMOTO_MIP_THREADS="1")
    q = subprocess.Popen([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(f), "--time-limit", "90", "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/"); r = {}
    for l in q.stderr:
        if (m := re.match(r"MIP: root LP (-?[\d.]+e?[+-]?\d*) \((\d+) iters", l)) and "lp" not in r: r["lp"] = float(m[1])
        if m := re.search(r"root bound (\S+) -> ([^;]+);", l): r["root"] = float(m[2]); break
    q.kill(); q.wait(); return r
for p in sys.argv[2].split(","):
    for s in sys.argv[1].split(","):
        for tag, off in (("off", 1 << 15), ("on", 0)):
            r = {"problem": p, "seed": int(s), "rule15": tag, **run(make(p, tag, off), s)}; open(D / "causal.jsonl", "a").write(json.dumps(r) + "\n"); print(json.dumps(r), flush=True)
