"""走らせ役: python run.py 出力.jsonl 並列数 上限秒 スレッド '腕の名前|MPS|種|環境変数 A=B,C=D' ...
並列 2 以上は当たりを付けるためだけで、時間の比べには使わない。ログは PS_LOG に置く"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
R = os.path.dirname(os.path.abspath(__file__)) + "/../../.."; W = R + "/analysis/rel240g_20261228/worker.py"; SRC = os.environ.get("PS_SRC", R); LOG = os.environ["PS_LOG"]; os.makedirs(LOG, exist_ok=True)
out, par, tl, th = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
def one(s):
    arm, mps, seed, ev = (s.split("|") + [""])[:4]; p = os.path.basename(mps)[:-4]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=SRC + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=seed, ENOMOTO_MIP_LOG="1"); env.update(x.split("=", 1) for x in ev.split(",") if x)
    t = time.time(); lf = f"{LOG}/{p}_{arm}_t{th}_s{seed}.log"
    with open(lf, "w") as f: pr = subprocess.run([sys.executable, W, "ours", mps, str(tl), th, "1e-4"], env=env, cwd="/", stdout=subprocess.PIPE, stderr=f, text=True, timeout=tl * 2 + 300)
    try: r = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
    except (IndexError, ValueError): r = dict(status="crash", rc=pr.returncode)
    r = dict(p=p, arm=arm, seed=int(seed), th=int(th), tl=tl, par=par, env=ev, **r, wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M:%S")); open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
    print(p, arm, f"{th}T s{seed}", r["status"], "z", r.get("objective"), "lb", r.get("bound"), "nodes", r.get("nodes"), "t", round(r.get("time") or -1, 1), flush=True)
with ThreadPoolExecutor(par) as ex: list(ex.map(one, sys.argv[5:]))
