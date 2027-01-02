"""根だけを切と入で見る: python3 rootab.py <秒> <並列> <FORMUP の値> 問題 ... → rootab.jsonl・logs/
1T・ENOMOTO_MIP_NODE_LIMIT=1。問題は <repo>/.miplib_cache/<名>.mps.gz。並列なので秒は目安 (当たるかと根の下界を見るだけ)。
欄: lp = 最初の根の LP、bound = 根の終わり (カットと再スタートの後) の下界、fu = FORMUP のログの行。"""
import gzip, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[1]; TL, J, V = sys.argv[1], int(sys.argv[2]), sys.argv[3]
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(W / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_NODE_LIMIT="1", ENOMOTO_T_MIP_SEED="1")
def one(p, v):
    env = base | ({"ENOMOTO_MIP_FORMUP": v} if v != "off" else {})
    try:
        q = subprocess.run([sys.executable, str(W / "analysis/rel240g_20261228/worker.py"), "ours", str(W / f".miplib_cache/{p}.mps.gz"), TL, "1", "1e-4"], env=env, capture_output=True, text=True, errors="replace", timeout=float(TL) * 2 + 120, cwd="/")
        out, err = q.stdout, q.stderr
    except subprocess.TimeoutExpired as e:
        out, err = "", (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
    r = next((json.loads(l) for l in reversed(out.splitlines()) if l.startswith("{")), dict(status="crash"))
    lp = next((m.group(1) for l in err.splitlines() if (m := re.search(r"MIP: root LP ([-0-9.e+]+) \(", l))), None)
    cl = next((l.split("MIP: ")[-1] for l in err.splitlines() if "cut loop done" in l), None)
    fu = [l.split("MIP: ")[-1] for l in err.splitlines() if "FORMUP" in l][:8]
    gzip.open(D / "logs" / f"root_{p}_{v}.log.gz", "wt").write(out + err)
    d = dict(p=p, v=v, lp=float(lp) if lp else None, bound=r.get("bound"), obj=r.get("objective"), st=r.get("status"), t=r.get("time"), cut=cl, fu=fu)
    open(D / "rootab.jsonl", "a").write(json.dumps(d, ensure_ascii=False) + "\n"); print(json.dumps(d, ensure_ascii=False)[:400], flush=True)
jobs = [(p, v) for p in sys.argv[4:] for v in ("off", V)]
with ThreadPoolExecutor(J) as E: list(E.map(lambda a: one(*a), jobs))
