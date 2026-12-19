"""1 問を 1 回解いて 1 行の JSON を出す (原因調べ用):
python analysis/regr240c_20261209/q.py 問題 スレッド 秒 [種] [ENOMOTO_MIP_X=値 ...]
rel240c と同じく scripts/run_miplib_benchmark.py --worker-ours を使う。ENOMOTO_* は外の環境から引き継がない。
結果は標準出力と res.jsonl に足す (tag= で印を付けられる)。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = Path(os.environ.get("WT", D.parents[1]))
p, th, tl = sys.argv[1], sys.argv[2], sys.argv[3]
rest = sys.argv[4:]
seed = rest.pop(0) if rest and "=" not in rest[0] else "1"
tag = ""
ov = {}
for a in rest:
    k, v = a.split("=", 1)
    if k == "tag": tag = v
    else: ov[k] = v
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
if tag and not ov and (D / "tags.json").exists():
    ov = dict(json.loads((D / "tags.json").read_text()).get(tag, {}))
env.update(ov); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = seed
mps = WT / ".miplib_cache" / f"{p}.mps"
t0 = time.time()
r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", tl, "--threads", th],
                   cwd=WT, env=env, capture_output=True, text=True)
try: res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
except Exception: res = {"status": "crash", "rc": r.returncode, "err": r.stderr[-500:]}
row = {"p": p, "th": th, "tl": tl, "seed": seed, "env": ov, "tag": tag, "status": res.get("status"),
       "time": round(res.get("time") or 0, 2), "nodes": res.get("nodes"), "obj": res.get("objective"), "wall": round(time.time() - t0, 1)}
print(json.dumps(row, ensure_ascii=False), flush=True)
with open(D / "res.jsonl", "a") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
