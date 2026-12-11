"""隠れた網の段階 2 (analysis/hidnet_20261201 の 8 節): P の大きな候補 6 問で、既定と ENOMOTO_MIP_HIDNET=a・c・ac を 1 スレッド・600 秒で比べる。
python analysis/hidnet_20261201/s2/run.py [同時に回す数 (既定 4)]。結果は res.jsonl ({problem, cfg, res, detect, hidden, sep})"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[2]
OUT = D / "res.jsonl"
PROBS = ["physiciansched6-2", "cvs16r128-89", "mzzv42z", "neos-1456979", "qiu", "neos-3083819-nubu"]
CFGS = {"d": None, "a": "a", "c": "c", "ac": "ac"}
NPAR = int(sys.argv[1]) if len(sys.argv) > 1 else 4
TL = 600
done = {(r["problem"], r["cfg"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()


def one(job):
    p, cfg = job
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_MIP_DEBUG_MCF": "1"})
    if CFGS[cfg]:
        env["ENOMOTO_MIP_HIDNET"] = CFGS[cfg]
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", "1"],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 300)
        out, err = pr.stdout, pr.stderr
    except subprocess.TimeoutExpired as e:
        out, err = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
    res = next((json.loads(l) for l in out.splitlines()[::-1] if l.startswith("{")), None)
    det = [l for l in err.splitlines() if l.startswith("MCF detect")]
    hid = [l for l in err.splitlines() if l.startswith("HIDNET nets")]
    sep = [re.match(r"MCF sep: (\d+) aggregations, (\d+) cands, ([\d.]+)s", l) for l in err.splitlines() if l.startswith("MCF sep")]
    sep = [m.groups() for m in sep if m]
    row = {"problem": p, "cfg": cfg, "wall": round(time.time() - t0, 1), "res": res, "detect": det, "hidden": hid,
           "sep": {"calls": len(sep), "aggs": sum(int(a) for a, _, _ in sep), "cands": sum(int(c) for _, c, _ in sep), "secs": round(sum(float(s) for _, _, s in sep), 3)}}
    with open(OUT, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(p, cfg, res and res.get("status"), res and res.get("root_bound"), res and round(res.get("time", 0), 1), flush=True)


jobs = [(p, c) for p in PROBS for c in CFGS if (p, c) not in done]
with ThreadPoolExecutor(NPAR) as ex:
    list(ex.map(one, jobs))
