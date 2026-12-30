"""根の終わりの下界と手間を腕ごとに比べる (節点 1、種 1、手間は数えた手間なので並列に流してよい):
python root.py 出力.jsonl 版の置き場 腕(,区切り。- は切) 問題...  (環境変数 TL=1 回の秒の上限 (既定 120)、PAR=並列 (既定 4)、TH=スレッド)"""
import concurrent.futures as cf, json, os, re, subprocess, sys
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../..")); out, py, arms, ps = sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4:]
ENV = lambda k, d: os.environ.get(k, d)  # noqa: E731
def one(p, a):
    e = dict(os.environ, PYTHONPATH=py, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=ENV("SEED", "1"), ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_LOG="1", **({} if a == "-" else {"ENOMOTO_MIP_TABSTAGE": a}))
    tl = float(ENV("TL", "120"))
    try: q = subprocess.run([sys.executable, f"{R}/analysis/rel240g_20261228/worker.py", "ours", f"{R}/.miplib_cache/{p}.mps", str(tl), ENV("TH", "1"), "1e-4"], cwd="/", env=e, capture_output=True, text=True, timeout=tl + 100)
    except subprocess.TimeoutExpired: return dict(p=p, a=a, err="timeout")
    if q.returncode: return dict(p=p, a=a, err=q.stderr[-300:])
    r = json.loads(q.stdout.splitlines()[-1]); t = re.findall(r"TICKS cpu \S+ total (\d+)", q.stderr)
    return dict(p=p, a=a, th=ENV("TH", "1"), tk=float(t[-1]) if t else None, st=[x for x in q.stderr.splitlines() if "TABSTAGE" in x], **r)
done = {(d["p"], d["a"]) for d in map(json.loads, open(out))} if os.path.exists(out) else set()
with cf.ThreadPoolExecutor(int(ENV("PAR", "4"))) as ex, open(out, "a") as f:
    for g in cf.as_completed([ex.submit(one, p, a) for p in ps for a in arms if (p, a) not in done]): f.write(json.dumps(g.result(), ensure_ascii=False) + "\n"); f.flush()
