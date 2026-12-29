"""小さい実験の走らせ役: python run.py 出力.jsonl 並列数 上限秒 スレッド '名前|MPS|ours か highs|種|環境変数 A=B,C=D' ...
ログは scratchpad (B18_LOG) に置く。相対ギャップは 1e-4 (どちらも)。並列 2 以上は当たりを付けるためだけに使い、時間の比べには使わない。"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(D, "../rel240g_20261228/worker.py"); SRC = os.environ.get("B18_SRC", "/home/user/es_b18"); LOG = os.environ["B18_LOG"]; CA = "/home/user/enomoto_solver/.miplib_cache/"
out, par, tl, th = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
def one(s):
    name, mps, who, seed, ev = (s.split("|") + [""])[:5]; mps = mps if mps.startswith("/") else CA + mps + ".mps"
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=SRC + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_LOG="1")
    env.update(x.split("=", 1) for x in ev.split(",") if x); lf = f"{LOG}/{name}_{who}_t{th}_s{seed}.log"; t = time.time()
    with open(lf, "w") as f: pr = subprocess.run([sys.executable, W, who, mps, str(tl), th, "1e-4"], env=env, cwd="/", stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl + 900)
    try: r = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except (IndexError, ValueError): r = dict(status="crash", rc=pr.returncode)
    r = dict(name=name, mps=os.path.basename(mps), who=who, seed=int(seed), th=int(th), tl=tl, par=par, env=ev, **r, wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M:%S")); open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
    print(name, who, f"{th}T s{seed}", r["status"], "z", r.get("objective"), "lb", r.get("bound"), "nodes", r.get("nodes"), "t", round(r.get("time") or -1, 1), "first", r.get("first"), flush=True); return r
with ThreadPoolExecutor(par) as ex: list(ex.map(one, sys.argv[5:]))
