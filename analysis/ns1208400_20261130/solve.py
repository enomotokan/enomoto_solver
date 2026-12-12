"""ns1208400 の 1 スレッドの遅れの調べ: python solve.py 版 名札 種 秒 [ENV=値 ...]。版は old (cd10d12f7、/home/user/venv_old) か new (この checkout)。
1 行の JSON を res.jsonl に足し、ログ (ENOMOTO_MIP_LOG=1) を logs/<名札>_s<種>.log.gz に書く。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
ver, tag, seed, tl = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]); extra = dict(kv.split("=", 1) for kv in sys.argv[5:])
PY = {"old": "/home/user/venv_old/bin/python", "new": sys.executable}[ver]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": seed, "ENOMOTO_MIP_LOG": "1"}); env.update(extra)
code = f"""
import time, sys
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
_, lp = bh._load_lp(Path({str(WT / '.miplib_cache' / 'ns1208400.mps')!r}))
m, _, _ = bh._build_our_model(lp)
t = time.perf_counter(); r = m.solve(None, False, {tl}, None, None, 1, True); t = time.perf_counter() - t
print('RESULT', r['status'], r['objective'], r['best_bound'], r['nodes'], round(t, 2), file=sys.stderr)
"""
cwd = "/tmp" if ver == "old" else WT   # old は checkout の python パッケージを拾わないよう別の場所から
out = subprocess.run([PY, "-c", code], env=env, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode(errors="replace")
(D / "logs").mkdir(exist_ok=True)
(D / "logs" / f"{tag}_s{seed}.log.gz").write_bytes(gzip.compress(out.encode()))
row = {"ver": ver, "tag": tag, "seed": int(seed), "tl": tl, "env": extra}
m = re.findall(r"^RESULT (.*)$", out, re.M)
if m: row["result"] = m[-1].split()
print(json.dumps(row))
with open(D / "res.jsonl", "a") as f: f.write(json.dumps(row) + "\n")
