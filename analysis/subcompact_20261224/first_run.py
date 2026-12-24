"""始めのサブ MIP 1 本が終わったところで打ち切る走り (解の値の比べ用。秒は比べない):
python3 first_run.py 出力.jsonl python/ の置き場 並列数 種の始め 種の終わり 問題の一覧.json...
同じ (問題, 種) の切と入で始めのサブ MIP は同じ。1 行 = {問題, 種, 札, 自由列, 状態, ノード, 解の値, 秒}。続きから回る。"""
import json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from ceil_ana import X
R = Path(__file__).resolve().parents[2]; OUT, PY, K, A, B = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:6])
P = sorted({p for f in sys.argv[6:] for p in json.load(open(f))})
done = {(r["p"], r["s"], r["tag"]) for r in map(json.loads, open(OUT))} if os.path.exists(OUT) else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1"); lock = threading.Lock()
def one(j):
    if j in done: return
    p, s, tag = j; env = dict(env0, ENOMOTO_T_MIP_SEED=str(s), **({"ENOMOTO_MIP_SUBCOMPACT": "1"} if tag == "on" else {}))
    c = [sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", "120", "--threads", "1"]
    q = subprocess.Popen(c, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/"); r = {}
    for l in q.stderr:
        if m := X.match(l):
            r = dict(free=int(m[1]), st=m[3], n=int(m[4]), obj=None if m[5] == "None" else float(m[5][5:-1]), t=float(m[6])); q.kill(); break
    q.stderr.close(); q.wait()
    with lock, open(OUT, "a") as f: f.write(json.dumps(dict(p=p, s=s, tag=tag, **r)) + "\n")
with ThreadPoolExecutor(K) as ex: list(ex.map(one, [(p, s, t) for s in range(A, B + 1) for p in P for t in ("off", "on")]))
print("DONE")
