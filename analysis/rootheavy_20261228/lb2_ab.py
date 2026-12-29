"""ENOMOTO_IPM_NORMAL_LB2 の切・入を、内点法 + クロスオーバーの明示 (1T) で続けて直列に比べる: python3 lb2_ab.py <出力.jsonl> <python/ の写し> <作業の置き場> <秒> 問題…
4T の自動は LB2_TH=4 LB2_SOLVER=auto を付ける (同時実行なので、内点法が系を選ぶ前に負けた回は kkt が空)。
選ばれた KKT 系の行・反復の数・目的値・内点法の用意の秒を残す"""
import json, os, re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; out, PY, W, TL = sys.argv[1:5]; Path(W).mkdir(exist_ok=True); TH, SV = os.environ.get("LB2_TH", "1"), os.environ.get("LB2_SOLVER", "ipm_crossover")
REL = 'import sys, highspy\nh = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(sys.argv[1]); a = h.getLp(); a.integrality_ = []; h.passModel(a); h.writeModel(sys.argv[2])'
C = 'import sys, time, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=int(sys.argv[3]), time_limit=float(sys.argv[2]), lp_solver=sys.argv[4], log=False); print("RES", s.status, round(time.time() - t, 3), repr(s.objective))'
E = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; E.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_DEBUG_IPM="1")
for i, p in enumerate(sys.argv[5:]):
    f = f"{W}/{p}.mps"; subprocess.run([sys.executable, "-c", REL, str(R / f".miplib_cache/{p}.mps"), f]); d = {}
    for a in ("0", "1") if i % 2 else ("1", "0"):
        q = subprocess.run([sys.executable, "-c", C, f, TL, TH, SV], env=dict(E, ENOMOTO_IPM_NORMAL_LB2=a), capture_output=True, text=True, errors="replace"); o = q.stderr + q.stdout
        kk = re.findall(r"IPM kkt=(.*) setup=(\S+)s", o); r = re.search(r"RES (\S+) (\S+) (\S+)", o)
        d[a] = dict(p=p, lb2=a, kkt=[k[0] for k in kk], setup=[float(k[1]) for k in kk], it=re.findall(r"IPM end status=(\w+) iters=(\d+)", o), st=r and r[1], t=r and float(r[2]), obj=r and r[3], early=re.findall(r"(giving up before the ordering|normal equations not ordered)", o))
        open(out, "a").write(json.dumps(d[a]) + "\n")
    Path(f).unlink(); same = all(d["0"][k] == d["1"][k] for k in ("kkt", "it", "st", "obj")); print(p, "同じ" if same else "違う", "秒", d["0"]["t"], "→", d["1"]["t"], "用意", d["0"]["setup"], "→", d["1"]["setup"], d["1"]["early"], flush=True)
