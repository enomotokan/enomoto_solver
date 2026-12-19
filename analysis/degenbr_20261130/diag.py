"""切り分け: python diag.py 問題 種 設定... (設定は def・degbr・m)。1 スレッド 600 秒。結果は diag.jsonl、ログは logs/diag_<問題>_<設定>_s<種>.log.gz"""
import gzip, json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
p, s = sys.argv[1], sys.argv[2]
CFG = {"def": {}, "degbr": {"ENOMOTO_MIP_DEGEN_BRANCH": "1"}, "m": {"ENOMOTO_MIP_DEGEN_BRANCH": "m"}, "l": {"ENOMOTO_MIP_DEGEN_BRANCH": "l"}}
for c in sys.argv[3:]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": s, "ENOMOTO_MIP_LOG": "1"}); env.update(CFG[c])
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
    (D / "logs" / f"diag_{p}_{c}_s{s}.log.gz").write_bytes(gzip.compress(o.encode()))
    row = {"problem": p, "cfg": c, "seed": int(s), "result": (re.findall(r"^RESULT (.*)$", o, re.M) or ["crash"])[-1].split()}
    m = re.search(r"DEGEN_BRANCH \(tid 0\): .*", o)
    if m: row["degen"] = m.group(0)
    print(json.dumps(row), flush=True)
    with open(D / "diag.jsonl", "a") as f: f.write(json.dumps(row) + "\n")
