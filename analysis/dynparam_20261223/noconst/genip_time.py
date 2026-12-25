"""gen-ip002 が b2 で 1 秒あたりのノード数を減らすのは本当か: python3 genip_time.py → res_genip.jsonl
前の計測はいつも def → b2 の順だったので、順を入れ替えながら 1 本ずつ回す。1T は 40 万ノードで止めて秒を、4T は 100 秒で止めてノード数を比べる。続きから回る。"""
import json, os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[2]; OUT = D / "res_genip.jsonl"
sys.path.insert(0, str(MAIN / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0 |= {"OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": str(MAIN / "python")}
mps = str(rb.fetch("gen-ip002", MAIN / ".miplib_cache")); n = len(OUT.read_text().splitlines()) if OUT.exists() else 0
JOBS = [(1, 3, a) for a in ("def", "b2", "b2", "def", "def", "b2")] + [(4, s, a) for s in (3, 4) for a in ("b2", "def", "def", "b2", "b2", "def")]
JOBS += [(1, 3, a) for a in ("cppz", "kfrac", "crow1", "kmax", "kfrac", "cppz")]  # 元の値の切り分け (下界と秒が def と b2 のどちらに合うか)
JOBS += [(1, 3, a) for a in ("def", "crow1,kfrac,kmax", "crow1,kfrac,kmax", "def", "def", "crow1,kfrac,kmax")]  # 絞った b2。ここからの def は b1 の 7 個入り
for t, s, a in JOBS[n:]:
    env = env0 | {"ENOMOTO_MIP_THREADS": str(t), "ENOMOTO_T_MIP_SEED": str(s), **({"ENOMOTO_MIP_NOCONST": a} if a != "def" else {}), **({"ENOMOTO_MIP_NODE_LIMIT": "400000"} if t == 1 else {})}
    o = subprocess.run([sys.executable, str(MAIN / "scripts/run_miplib_benchmark.py"), "--worker-ours", mps, "--time-limit", "600" if t == 1 else "100", "--threads", str(t)], env=env, capture_output=True, text=True, cwd="/").stdout
    r = json.loads(o.strip().splitlines()[-1])
    with open(OUT, "a") as f: f.write(json.dumps({"threads": t, "seed": s, "arm": a, "result": r}) + "\n")
    print(t, s, a, r["status"], r["nodes"], round(r["time"], 1), round(r["nodes"] / r["time"]), r["objective"], r["bound"], flush=True)
