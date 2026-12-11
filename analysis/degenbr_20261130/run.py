"""試作 ENOMOTO_MIP_DEGEN_BRANCH の確かめ: python run.py 名前 問題1,問題2,...  (種 1〜3 × {def, degbr}、1 スレッド、600 秒、ENOMOTO_MIP_LOG=1)。
同じ (問題, 種) の def と degbr は続けて同じ機械で解く。結果は res_<名前>.jsonl、ログは logs/<問題>_<設定>_s<種>.log.gz"""
import gzip, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
name, probs = sys.argv[1], sys.argv[2].split(",")
CFG = {"def": {}, "degbr": {"ENOMOTO_MIP_DEGEN_BRANCH": "1"}, "degl": {"ENOMOTO_MIP_DEGEN_BRANCH": "l"}}
(D / "logs").mkdir(exist_ok=True)
done = set()
out_f = D / f"res_{name}.jsonl"
if out_f.exists():
    done = {(r["problem"], r["cfg"], r["seed"]) for r in map(json.loads, open(out_f))}
for p in probs:
    for s in (1, 2, 3):
        for c, extra in CFG.items():
            if (p, c, s) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "ENOMOTO_MIP_LOG": "1"}); env.update(extra)
            code = f"""
import time, sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
_, lp = bh._load_lp(Path({str(WT / '.miplib_cache' / (p + '.mps'))!r}))
m, _, _ = bh._build_our_model(lp)
t = time.perf_counter(); r = m.solve(None, False, 600, None, None, 1, True); t = time.perf_counter() - t
print('RESULT', r['status'], r['objective'], r['best_bound'], r['nodes'], round(t, 2), file=sys.stderr)
"""
            o = subprocess.run([sys.executable, "-c", code], env=env, cwd=WT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode(errors="replace")
            (D / "logs" / f"{p}_{c}_s{s}.log.gz").write_bytes(gzip.compress(o.encode()))
            row = {"problem": p, "cfg": c, "seed": s, "machine": name}
            m = re.findall(r"^RESULT (.*)$", o, re.M)
            row["result"] = m[-1].split() if m else ["crash"]
            m = re.search(r"DEGEN_BRANCH \(tid 0\): node LPs measured (\d+), mean dual degeneracy ([\d.]+), weight ([-+.\de]+)", o)
            if m: row["degen"] = [int(m.group(1)), float(m.group(2)), float(m.group(3))]
            print(json.dumps(row), flush=True)
            with open(out_f, "a") as f: f.write(json.dumps(row) + "\n")
