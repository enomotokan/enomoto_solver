"""FINALCHK (§7) の確かめ: P58 の各問を ENOMOTO_MIP_DEBUG_FINALCHK=1 (終わりの研磨が解けず確かめた解が悪い場合を作る) で 1 回ずつ解き、
返した解の目的値を miplib2017-v31.solu の既知の値と比べる (最適と言った回は一致、時間切れの回は既知の最適値より悪いか等しい)。
使い方 (作業木の根から): python analysis/primal4t_20261211/s2/fcdbg.py 出力.jsonl 秒 スレッド数"""
import json, os, re, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb  # noqa: E402
from probs import PROBS  # noqa: E402
out, tl, th = sys.argv[1], sys.argv[2], sys.argv[3]
solu = {}
for l in open(WT / "scripts/miplib2017-v31.solu"):
    f = l.split()
    if len(f) >= 3 and f[0] in ("=opt=", "=best="):
        solu[f[1]] = (f[0], float(f[2]))
done = {json.loads(l)["problem"] for l in open(out)} if os.path.exists(out) else set()
for p in PROBS:
    if p in done:
        continue
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(ENOMOTO_MIP_THREADS=th, ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_FINALCHK="1")
    r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, WT / ".miplib_cache")), "--time-limit", tl, "--threads", th],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=float(tl) * 4 + 300)
    res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
    fc = [l for l in r.stderr.splitlines() if l.startswith("MIP: FINALCHK: returned")]
    z, (kind, ref) = res.get("objective"), solu.get(p, ("?", None))
    ok = None
    if z is not None and ref is not None:
        tol = 1e-6 * max(1.0, abs(ref))
        ok = abs(z - ref) <= tol if (res["status"] == "optimal" and kind == "=opt=") else z >= ref - tol if kind == "=opt=" else None
    rec = {"problem": p, "status": res["status"], "objective": z, "ref": ref, "kind": kind, "ok": ok, "finalchk": fc[-1][len("MIP: FINALCHK: "):] if fc else None}
    with open(out, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)
