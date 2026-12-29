"""根のカットの後の LP から葉を広げて測る: python run.py 出力.jsonl 並列数 [問題 ...]  (続きから。問題を省くと problems.json の全部)
1 スレッド・種 1・ノード上限 1。ログは環境変数 DB_LOG の置き場。DB_DUMP があれば根の LP と葉をそこに書く"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; W = D.parent / "rel240g_20261228/worker.py"
OPT = json.loads((D / "problems.json").read_text())["opt"]
out, par = D / sys.argv[1], int(sys.argv[2]); ps = sys.argv[3:] or sorted(OPT)
LOG = Path(os.environ["DB_LOG"]); LOG.mkdir(exist_ok=True); TL = float(os.environ.get("DB_TL", 460))
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
def one(p):
    if p in done: return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_MIP_COMPSPLIT="0",
               ENOMOTO_MIP_DISJLEAF="64", ENOMOTO_T_MIP_DISJLEAF_OPT=repr(OPT[p]), ENOMOTO_T_MIP_DISJLEAF_SECS=os.environ.get("DB_SECS", "60"))
    if os.environ.get("DB_DUMP"): env["ENOMOTO_MIP_DISJLEAF_DUMP"] = os.environ["DB_DUMP"] + "/" + p
    lf = LOG / (p + ".log"); t = time.time()
    with open(lf, "w") as f:
        try:
            pr = subprocess.run([sys.executable, str(W), "ours", str(WT / f".miplib_cache/{p}.mps"), str(TL), "1", "1e-4"], env=env, cwd="/", stdout=subprocess.PIPE, stderr=f, text=True, timeout=TL + 200); rc = pr.returncode
            r = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        except (IndexError, ValueError): r = dict(status="crash", rc=rc)
        except subprocess.TimeoutExpired: r = dict(status="killed")
    g = {"DLROOT": [], "DLEAF": [], "DLEND": []}
    for l in open(lf, errors="replace"):
        k = l.split(" ", 1)[0]
        if k in g: g[k].append(json.loads(l.split(" ", 1)[1]))
    r = dict(problem=p, opt=OPT[p], **r, wall=round(time.time() - t, 1), root=g["DLROOT"], leaf=g["DLEAF"], end=g["DLEND"])
    open(out, "a").write(json.dumps(r) + "\n")
    e = {x["mode"]: x for x in g["DLEND"]}
    print(p, r["status"], r["wall"], "z", g["DLROOT"][-1]["z"] if g["DLROOT"] else None, "opt", OPT[p], [(m, x["why"], x["live"], x["lb"], x["iters"]) for m, x in e.items()], flush=True)
with ThreadPoolExecutor(par) as ex: list(ex.map(one, ps))
