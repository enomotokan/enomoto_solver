"""札 ENOMOTO_LP_GAP_ORIG の切・入で LP を 1T の内点法 + クロスオーバーで解き、クロスオーバーの記録 (秒を除く) が分かれたかを見る。
使い方: pathcmp.py 版 出力.jsonl 秒の上限 札の並び(例 01) LP.mps [ENV=値 …]。続きから回らない (1 問 1 行)"""
import json, os, re, subprocess, sys, time
V, O, TL, order, f, *kv = sys.argv[1:]
C = '''import sys, json, time, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, lp_solver="ipm_crossover", time_limit=float(sys.argv[2]), log=False); w = time.time() - t
E = dict(_core.last_solve_events()); print("R" + json.dumps(dict(st=s.status, obj=s.objective, wall=round(w, 2), fin=round(E["simplex_end"] - E["ipm_end"], 2) if "ipm_end" in E and "simplex_end" in E else None, ev=[k for k in E if k.startswith("xo_")])))'''
B = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V, ENOMOTO_DEBUG_CROSSOVER="1", ENOMOTO_DEBUG_LPCHECK="1") | dict(x.split("=", 1) for x in kv)
o = dict(p=os.path.basename(f)[:-4], d=os.path.basename(os.path.dirname(f))); L = {}
for a in order:
    q = subprocess.run([sys.executable, "-c", C, f, TL], env=dict(B, ENOMOTO_LP_GAP_ORIG=a), capture_output=True, text=True, errors="replace")
    o[a] = json.loads("{" + q.stdout.split("R{", 1)[1]) if "R{" in q.stdout else dict(st=f"rc{q.returncode}")
    gaps = [l for l in q.stderr.splitlines() if l.startswith("CROSSOVER") and "gap" in l]
    L[a] = [re.sub(r"(t|total|ftran|btran|update|refactor|rows|ratio|price|time)=[\d.]+s?|[\d.]+s\b", "", l) for l in q.stderr.splitlines() if l.startswith("CROSSOVER") and "deadline" not in l]
    o[a]["gaps"] = [re.sub(r" t=.*", "", l)[10:170] for l in gaps][:12]
    o[a]["off"] = [l[12:] for l in q.stderr.splitlines() if l.startswith("OBJ_OFFSET")]
    o[a]["chk"] = [l[9:] for l in q.stderr.splitlines() if l.startswith("LPCHECK")]
strip = lambda ls: [re.sub(r"(rel )?gap=\S+", "", l) for l in ls]
o["same"] = strip(L[order[0]]) == strip(L[order[-1]]) and o[order[0]].get("ev") == o[order[-1]].get("ev")
open(O, "a").write(json.dumps(o, ensure_ascii=False) + "\n")
print(o["d"], o["p"], "同じ" if o["same"] else "**分かれた**", *(f"{a}: {o[a]['st']} {o[a].get('obj')} {o[a].get('wall')} fin={o[a].get('fin')}" for a in order), flush=True)
