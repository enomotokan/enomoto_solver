"""メモリの見張りの止めの合図の点検: 使えるメモリを小さく偽って (ENOMOTO_T_MIP_MEMCAP_MB) いろいろな時点で求解を止め、返った状態・解・下界が
既知の最適値 (.solu) と矛盾しないかを見る。python3 haltcheck.py <版の python の道> <スレッド> <秒> <上限の MB,…> <問題,…>"""
import json, os, re, subprocess, sys
from pathlib import Path
WT = Path(__file__).resolve().parents[2]; PY, TH, TL = sys.argv[1:4]
ref = {}
for l in open(WT / "scripts/miplib2017-v31.solu"):
    w = l.split()
    if w and w[0] == "=opt=": ref[w[1]] = float(w[2])
    elif w and w[0] == "=inf=": ref[w[1]] = None
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(PYTHONPATH=PY, OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_MEMCAP_SECS="0.02")
bad = n = 0; st = {}
for mb in sys.argv[4].split(","):
    for p in sys.argv[5].split(","):
        if p not in ref: print("ref なし", p); continue
        mps = next((d / f"{p}.mps" for d in (WT / ".miplib_cache", Path("/home/user/miplib_dl")) if (d / f"{p}.mps").exists()), None)
        if mps is None: print("mps なし", p); continue
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", TL, "--threads", TH], env=dict(env0, ENOMOTO_T_MIP_MEMCAP_MB=mb), capture_output=True, text=True, cwd="/")
        r = next((json.loads(l) for l in reversed(pr.stdout.splitlines()) if l.startswith("{")), {"status": "crash " + pr.stderr[-300:]})
        z, o, b, s = ref[p], r.get("objective"), r.get("bound"), r["status"]
        mx = " maximize" in pr.stderr.lower(); tol = 1e-4 * max(1.0, abs(z or 0))
        e = []
        if s.startswith("crash"): e.append("落ちた")
        if z is not None and s in ("infeasible", "unbounded", "infeasible_or_unbounded"): e.append("実行不能と誤答")
        if z is not None and s == "optimal" and abs(o - z) > tol: e.append("最適値が違う")
        # 解と下界は最適値を挟む (最大化の向きも許す)
        if z is not None and o is not None and b is not None and abs(b) < 1e18 and not (min(o, b) - tol <= z <= max(o, b) + tol): e.append("解と下界が最適値を挟まない")
        n += 1; bad += bool(e); st[s[:12]] = st.get(s[:12], 0) + 1
        stop = re.search(r"MEMCAP: stopping.*", pr.stderr)
        print(mb, p, s[:40], o, b, z, r.get("time"), stop[0][8:] if stop else "-", " ".join(e), flush=True)
print("本数", n, "誤り", bad, st)
