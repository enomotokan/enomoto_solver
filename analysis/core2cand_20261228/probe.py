"""見ていない 75 問で core2 が働くかの数え: python probe.py [同時 3]  (版は PYTHONPATH)。1T・60 秒・役だけ (`1sehv`)、MIP: CORE2 の始めと終わりの行を記す"""
import concurrent.futures as cf, json, os, re, subprocess, sys, threading
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; OUT = D / "probe.jsonl"; lk = threading.Lock()
done = {json.loads(l)["problem"] for l in OUT.read_text().splitlines()} if OUT.exists() else set()


def one(p):
    if p in done:
        return
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CORE2="1sehv")
    try:
        q = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "60", "--threads", "1"], cwd=WT, env=env, capture_output=True, text=True, timeout=240)
        out = q.stdout + q.stderr
    except subprocess.TimeoutExpired as e:
        out = "TIMEOUT\n" + (e.stderr or b"").decode(errors="replace")
    ls = [l for l in out.splitlines() if "CORE2:" in l]; st = [l for l in ls if " cores " in l]
    lb = lambda l: float(re.search(r"bound (\S+)", l)[1])  # noqa: E731
    r = dict(problem=p, na=any("not applicable" in l for l in ls), cores=int(re.search(r"cores (\d+)", st[-1])[1]) if st else None, lb0=lb(st[0]) if st else None, lb1=lb(st[-1]) if st else None,
             timeout=out.startswith("TIMEOUT"), build=next((l for l in ls if "build:" in l), None), last=st[-1] if st else (ls[-1] if ls else None), res=next((l[:200] for l in out.splitlines()[::-1] if l.startswith("{")), None))
    with lk, open(OUT, "a") as f:
        f.write(json.dumps(r) + "\n")
    print(p, r["na"], r["cores"], r["lb0"], r["lb1"], r["timeout"], flush=True)


with cf.ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 3) as ex:
    list(ex.map(one, json.loads((D / "unseen.json").read_text())))
