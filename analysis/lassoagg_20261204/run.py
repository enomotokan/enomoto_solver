"""lasso の集約 (ENOMOTO_MIP_LASSOAGG) の最小の計測: python run.py 設定 [問題 ...]
1 スレッド・60 秒・種 1 で解き、根の閉じた割合・集約行の bad column の数 (ENOMOTO_MIP_LASSOAGG_LOG)・時間を res_<設定>.jsonl に足す
(途中から再開できる。並べずに 1 問ずつ)。閉じた割合 c = (根のカットのループの後の LP 値 − 最初の LP 値) / (参照値 − 最初の LP 値)、
参照値は scripts/miplib2017-v31.solu (analysis/rootstop_20261121/cmp.py と同じ)。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
CFGS = {"def": {}, "l1": {"ENOMOTO_MIP_LASSOAGG": "1"}, "la": {"ENOMOTO_MIP_LASSOAGG": "a"}, "g": {"ENOMOTO_MIP_LASSOAGG": "g"}, "s": {"ENOMOTO_MIP_LASSOAGG": "s"}}
TAG = sys.argv[1]
PROBS = sys.argv[2:] or ["lotsize", "milo-v12-6-r2-40-1", "neos-4954672-berkel"]
REF = {}
for l in open(WT / "scripts/miplib2017-v31.solu"):
    t = l.split()
    if len(t) >= 3 and t[0] in ("=opt=", "=best="): REF[t[1]] = float(t[2])
out = D / f"res_{TAG}.jsonl"
done = {json.loads(l)["problem"] for l in open(out)} if out.exists() else set()
ENV = {"ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_CUTSTOP_LOG": "1", "ENOMOTO_MIP_LASSOAGG_LOG": "1"}
for p in PROBS:
    if p in done: continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(ENV); env.update(CFGS[TAG])
    t0 = time.time()
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "60", "--threads", "1"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=900)
    res = {}
    try: res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    except Exception: pass  # noqa: BLE001
    L = r.stderr.splitlines()
    lp0 = next((float(m.group(1)) for l in L if (m := re.match(r"MIP: root LP (\S+) \(", l))), None)
    cs = [c for c in (json.loads(l[len("CUTSTOP "):]) for l in L if l.startswith("CUTSTOP {")) if not c.get("bg")]
    la = [l for l in L if l.startswith("LASSOAGG ") and " s " not in l[:12]]
    sr = [l for l in L if l.startswith("LASSOAGG s ")]
    obj1 = cs[0]["obj1"] if cs else None
    c = None
    if p in REF and lp0 is not None and obj1 is not None and abs(REF[p] - lp0) > 1e-9:
        c = (obj1 - lp0) / (REF[p] - lp0)
    row = {"problem": p, "cfg": TAG, "status": res.get("status"), "time": res.get("time"), "objective": res.get("objective"),
           "nodes": res.get("nodes"), "root_bound": res.get("root_bound"), "lp0": lp0, "obj1": obj1, "closed": c,
           "cutstops": cs, "lassoagg": la[-1] if la else None, "nlassoagg_lines": len(la), "s_lines": sr[:200], "n_s_lines": len(sr), "wall": round(time.time() - t0, 1)}
    with open(out, "a") as f: f.write(json.dumps(row) + "\n")
    print(p, TAG, row["status"], row["time"], c, row["lassoagg"], flush=True)
