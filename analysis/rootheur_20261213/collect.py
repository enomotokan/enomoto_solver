"""根のヒューリスティクスの手間と成果を集める (ROOTHEUR_ALLOC の下調べ): python collect.py 名前 [スレッド数] [問題,...]
問題は analysis/lcgnbr_20261213/shards.json の 8 分担の全部 (gapb 32 問 + P58 58 問 + lcgproof の残り 11 問 = 101 問)。
既定・種 1・ENOMOTO_MIP_NODE_LIMIT=1 (根で止める)・時間の上限 600 秒で解き、診断 ENOMOTO_MIP_DEBUG_RHSTAT・ENOMOTO_MIP_DET_DIAG の行から、
外側の根のヒューリスティクス 1 本ごとの (名前, 秒, 手間の増え, 見つけたか, 前後の暫定解) と、根の下界を rh_<名前>.jsonl に書く。
標準エラーは logs/<名前>/<問題>.log (コミットしない)。途中から再開できる。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
name = sys.argv[1]
th = sys.argv[2] if len(sys.argv) > 2 else "1"
if len(sys.argv) > 3:
    probs = sys.argv[3].split(",")
else:
    probs = [p for sh in json.loads((WT / "analysis/lcgnbr_20261213/shards.json").read_text())["shards"] for p in sh]
OUT = D / f"rh_{name}.jsonl"
done = {json.loads(l)["problem"] for l in open(OUT)} if OUT.exists() else set()
LOG = D / "logs" / name
LOG.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
for p in probs:
    if p in done:
        continue
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_RHSTAT="1", ENOMOTO_MIP_DET_DIAG="1",
               ENOMOTO_MIP_NODE_LIMIT="1", OPENBLAS_NUM_THREADS="1")
    try:
        r = subprocess.run([sys.executable, "scripts/run_miplib_benchmark.py", "--worker-ours", str(mps), "--time-limit", "600", "--threads", th],
                           cwd=WT, env=env, capture_output=True, text=True, timeout=1500)
        err, out = r.stderr, r.stdout
    except subprocess.TimeoutExpired as e:
        err, out = (e.stderr or b"").decode() if isinstance(e.stderr, bytes) else (e.stderr or ""), ""
    (LOG / f"{p}.log").write_text(err)
    res = next((json.loads(l) for l in reversed(out.splitlines()) if l.startswith("{")), {})
    heurs = []
    last_tk = None
    pend = None
    for l in err.splitlines():
        if l.startswith("RHSTAT main\t"):
            f = l.split("\t")
            pend = dict(name=f[1], secs=float(f[2]), lp_iters=int(f[3]), found=int(f[4]), z0=f[5], z1=f[6], at=float(f[7]), restarts=int(f[8]))
        m = re.match(r"DET_DIAG ticks after root heuristic (.+): \[(.*)\]", l)
        if m and pend is not None and m.group(1) == pend["name"]:
            tk = sum(int(x) for x in m.group(2).split(",") if x.strip())
            pend["ticks_total"] = tk
            heurs.append(pend)
            pend = None
        m = re.match(r"MIP: root heuristic (.+): skipped \((.+)\)", l)
        if m:
            heurs.append(dict(name=m.group(1), skipped=m.group(2)))
        if l.startswith("RHSTAT par\t"):
            f = l.split("\t")
            heurs.append(dict(par=f[1], secs=float(f[2]), raw=l))
    rec = dict(problem=p, threads=th, status=res.get("status"), time=res.get("time"), root_bound=res.get("root_bound"), objective=res.get("objective"),
               first_solution_time=res.get("first_solution_time"), heurs=heurs)
    with open(OUT, "a") as f:
        f.write(json.dumps(rec) + "\n")
    nf = sum(1 for h in heurs if h.get("found"))
    print(f"{p}: {res.get('status')} {res.get('time')} heurs {len([h for h in heurs if 'secs' in h])} found {nf}", flush=True)
