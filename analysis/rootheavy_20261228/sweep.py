"""c・d の数え: LP (MIPLIB の整数の印を外したもの、Mittelmann の LP) を 1T の内点法 + クロスオーバーで解き、
KKT の大きさ (因子の非零・演算量・上限で落ちたか) と、押し出しの本数・秒・あきらめたときの残りを取る。結論の出る行 (押し出しの終わり・あきらめ・因子が大きすぎる) が出たら止める。
環境変数: SUF (腕の名)・FULL=1 (結論の行で止めない)・PERM (並べ替えの種)・SWEEP_PY (使う python/ の置き場)。
python3 sweep.py <出力.jsonl> <秒の上限> <同時の本数> <作業の置き場> miplib|mitt [問題…]"""
import json, os, re, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; out = Path(sys.argv[1]); TL = float(sys.argv[2]); J = int(sys.argv[3]); W = Path(sys.argv[4]); W.mkdir(exist_ok=True); kind = sys.argv[5]
SUF = os.environ.get("SUF", ""); done = {(json.loads(l)["p"], json.loads(l)["suf"]) for l in open(out)} if out.exists() else set()
C = r'''
import sys, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1]); print("READ", flush=True, file=sys.stderr)
s = M.solve(threads=1, time_limit=float(sys.argv[2]), lp_solver="ipm_crossover"); print("RESULT", s.status, repr(s.objective))
'''
REL = r'''
import sys, highspy
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])
'''
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_") or SUF}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ.get("SWEEP_PY", str(R / "python")), ENOMOTO_DEBUG_IPM="1", ENOMOTO_DEBUG_CROSSOVER="1")
KEEP = re.compile(r"^(PROGRESS main|IpmKkt|AugKkt|NormalKkt|IPM kkt|IPM factor too|IPM factor brea|CROSSOVER (push trial|ipm|m=|basis|leftover|megiddo|dual_push|vertex obj))")
END = re.compile(r"giving up the crossover|push trial: \d+ superbasics|not retrying|CROSSOVER megiddo pivots"); FULL = os.environ.get("FULL") == "1"
def one(p):
    f = W / f"{p}.mps"; t0 = time.time()
    if kind == "miplib": subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), str(f)], timeout=900)
    else:
        d = W.parent / "mittlp"; b = d / f"{p}.mps.bz2"
        if b.exists(): subprocess.run(["bash", "-c", f"bzcat '{b}' > '{f}'"])
        else: subprocess.run(["bash", "-c", f"bzcat '{d}/{p}.bz2' > '{f}.e' && '{d}/emps' '{f}.e' > '{f}'; rm -f '{f}.e'"])
    if os.environ.get("PERM"): subprocess.run([sys.executable, "-I", str(R / "analysis/frac_20261226/permute_mps.py"), str(f), str(f) + ".p", os.environ["PERM"]], check=True); os.replace(str(f) + ".p", f)
    q = subprocess.Popen([sys.executable, "-c", C, str(f), str(TL)], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace"); L = []; r = {"p": p, "suf": SUF, "end": "終わり"}; t0 = None
    tm = threading.Timer(TL + 300, q.kill); tm.start()
    for l in q.stderr:
        if l.startswith("READ"): t0 = time.time(); continue
        if KEEP.match(l): L.append(f"{time.time() - (t0 or time.time()):.1f} {l.strip()[:230]}")
        if END.search(l) and not FULL: r["end"] = "結論の行"; q.kill(); break
    so = q.stdout.read(); q.wait(); tm.cancel(); f.unlink(missing_ok=True)
    r.update(t=round(time.time() - (t0 or time.time()), 1), res=so[so.rfind("RESULT"):].strip() if "RESULT" in so else None, rc=q.returncode, L=L); return r
if len(sys.argv) > 6: P = sys.argv[6:]
else: P = [json.loads(l) for l in open(H / ("collen.jsonl" if kind == "miplib" else "collen_mitt.jsonl"))]; P = [r["p"] for r in sorted(P, key=lambda r: r["nnz"])]
with ThreadPoolExecutor(J) as ex, open(out, "a") as o:
    for r in ex.map(one, [p for p in P if (p, SUF) not in done]): o.write(json.dumps(r, ensure_ascii=False) + "\n"); o.flush(); print(r["p"], r["end"], r["t"], r["res"], [x for x in r["L"] if "giving" in x or "too large" in x], flush=True)
