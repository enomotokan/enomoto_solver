"""組ごとの秒の比べ: python sec_vb.py スレッド 出力.jsonl 版の置き場 問題... (環境変数 VAR=試作の環境変数 (既定 ENOMOTO_MIP_VBMAT)、ARMS=腕 (既定 -,r,t。- は切)、SEEDS=種、TL=上限の秒)
1T は同じ問題の腕を同時に 1 本ずつ別の核で (込み具合が腕で同じ)、4T は 1 本ずつ直列に、順を問題と種で回す。"""
import atexit, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")); th, out, py = sys.argv[1:4]; ps = sys.argv[4:]; G = os.environ.get
VAR, ARMS, SEEDS, TL = G("VAR", "ENOMOTO_MIP_VBMAT"), G("ARMS", "-,r,t").split(","), [int(s) for s in G("SEEDS", "1").split()], float(G("TL", "300"))
M = R + "/.git/measuring"; open(M, "w").write(f"pid {os.getpid()}\nwhat VBMAT の秒 {th}T\n"); atexit.register(lambda: os.path.exists(M) and os.remove(M))
def run(p, s, a, cpu):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=py, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s))
    if a != "-": e[VAR] = a
    c = ["taskset", "-c", str(cpu)] if cpu is not None else []
    try: q = subprocess.run(c + [sys.executable, R + "/analysis/rel240g_20261228/worker.py", "ours", f"{R}/.miplib_cache/{p}.mps", str(TL), th, "1e-4"], cwd="/", env=e, capture_output=True, text=True, timeout=3 * TL + 120)
    except subprocess.TimeoutExpired: return dict(p=p, s=s, a=a, th=th, status="hang")
    return dict(p=p, s=s, a=a, th=th, **(json.loads(q.stdout.splitlines()[-1]) if q.returncode == 0 else dict(status="crash", err=q.stderr[-300:])))
done = {(d["p"], d["s"], d["a"]) for d in map(json.loads, open(out))} if os.path.exists(out) else set()
with open(out, "a") as f, ThreadPoolExecutor(len(ARMS)) as ex:
    for s in SEEDS:
        for i, p in enumerate(ps):
            k = (i + s) % len(ARMS); A = [a for a in ARMS[k:] + ARMS[:k] if (p, s, a) not in done]
            for r in (ex.map(lambda t: run(p, s, t[1], t[0]), enumerate(A)) if th == "1" else (run(p, s, a, None) for a in A)): f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush()
