"""AMD と METIS を順に計算する枝が、同時に計算する枝と同じ答えか: python3 seqorder.py <版の PYTHONPATH> <問題.mps…>
4T の内点法 + クロスオーバーで、同時に計算するパターンの下限を 1 にして、見せる上限を大きく (同時)・1 バイト (順に) の 2 通りで解き、並べ替えの結果の行と解の全桁を比べる。"""
import os, re, subprocess, sys
W = '''import sys, hashlib, struct, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1]); s = M.solve(threads=4, time_limit=60.0, log=False, seed=1, lp_solver="ipm_crossover"); x = M._solution_x; print("RES", s.status, repr(s.objective), hashlib.md5(struct.pack(f"{len(x)}d", *x)).hexdigest()[:12] if x is not None else None)'''
E0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; bad = 0
for f in sys.argv[2:]:
    o = []
    for lim in (1 << 50, 1):
        t = subprocess.run([sys.executable, "-c", W, f], env=dict(E0, PYTHONPATH=sys.argv[1], OPENBLAS_NUM_THREADS="1", ENOMOTO_T_CHOL_ORDER_PAR_NNZ="1", ENOMOTO_T_MIP_MEMGUARD_LIMIT=str(lim), ENOMOTO_MIP_MEMGUARD_TRACE="1", ENOMOTO_DEBUG_IPM="1"), capture_output=True, text=True, cwd="/")
        a = t.stdout + t.stderr
        o.append((re.findall(r"RES .*", a), [re.sub(r"\(METIS [\d.]+s\)", "", l) for l in re.findall(r"NormalKkt: (?:AMD|METIS) .*", a)], sorted(set(re.findall(r"fits [\d.]+ GB: (\w+)", a)))))
    same = o[0][:2] == o[1][:2] and bool(o[0][0]); bad += not same
    print(os.path.basename(f), "一致" if same else f"**違う** {o}", o[0][0], "並べ替えの行", len(o[0][1]), "枝", o[0][2], o[1][2], flush=True)
print("違い", bad)
