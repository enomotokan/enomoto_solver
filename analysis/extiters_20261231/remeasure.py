"""診断 ENOMOTO_DEBUG_EXT_ITERS が根拠の計測に付いていた既定の、診断なしの測り直し: python3 remeasure.py <組> <直した版> <直す前の版> <LP の置き場> <並べ替えの置き場> <出力>
lp   = クロスオーバーの修復の使い回し (XO_REPAIR_REUSE + PRIMAL_SHIFT_INFEAS) の既定と切。1T の LP、内点法から全部、2 回交互
hint = 仕上げに非基底の向きを渡す (XO_MIP_CLEANUP_HINT) の既定と切。根の LP を内点法 + クロスオーバーだけで解く診断 (ROOTLP_BOTH)、4T、2 回交互
cold = 直す前の版で、スラックの基底から始める単体法が診断の有無で変わらないことの確かめ (解のハッシュ)"""
import json, os, subprocess, sys
from pathlib import Path
G, V, V0, L, LQ, O = sys.argv[1:7]; R = Path(__file__).resolve().parents[2]
B = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO")} | dict(OPENBLAS_NUM_THREADS="1")
C = '''
import sys, time, json, hashlib, enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, lp_solver=sys.argv[2], time_limit=600, log=False); w = time.time() - t
E = dict(_core.last_solve_events()); h = None
if s.objective is not None: h = hashlib.md5(repr([M._variable_value(v) if False else s[v] for v in M.variables]).encode()).hexdigest()[:12] if hasattr(s, "__getitem__") else None
print("R" + json.dumps(dict(st=s.status, obj=repr(s.objective), wall=round(w, 2), fin=round(E.get("simplex_end", 0) - E.get("ipm_end", 0), 2), hash=h)))
'''
def lp(f, solver, v, **k):
    q = subprocess.run([sys.executable, "-c", C, f, solver], env=dict(B, PYTHONPATH=v, **k), capture_output=True, text=True, errors="replace")
    return json.loads(q.stdout.split("R", 1)[1]) if q.returncode == 0 else dict(st="rc%d" % q.returncode, err=q.stderr[-300:])
def root(p, **k):
    env = dict(B, PYTHONPATH=V, ENOMOTO_MIP_ROOTLP_BOTH_DIAG="1", ENOMOTO_MIP_ROOTLP_IPM_ONLY="1", ENOMOTO_MIP_THREADS="4", **k)
    q = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(R / f".miplib_cache/{p}.mps"), "--time-limit", "300", "--threads", "4"], env=env, capture_output=True, text=True, errors="replace")
    x = [l for l in q.stderr.splitlines() if l.startswith("ROOTLP_BOTH ")]
    return {a: b for a, b in json.loads(x[-1][12:]).items() if a in ("st_i", "obj_i", "t_ipm", "t_xo", "t_i")} if x else dict(err=q.stderr[-300:])
def rec(**d): open(O, "a").write(json.dumps(d, ensure_ascii=False) + "\n"); print(*d.values(), flush=True)
if G == "lp":
    off = dict(ENOMOTO_T_XO_REPAIR_REUSE="0", ENOMOTO_T_PRIMAL_SHIFT_INFEAS="0")
    for n, f in [("irish-electricity", L), ("irish-electricity_q1", LQ), ("neos-3216931-puriri", L), ("map10", L), ("neos-2987310-joes", L)]:
        for i in range(2):
            for a in (("既定", "切"), ("切", "既定"))[i]: rec(組=G, 問題=n, 腕=a, 回=i, **lp(f"{f}/{n.split('_q')[0]}.mps", "ipm_crossover", V, **(off if a == "切" else {})))
if G == "hint":
    for n in ("physiciansched6-2", "neos-933966", "chromaticindex512-7", "cryptanalysiskb128n5obj14"):
        for i in range(2):
            for a in (("既定", "切"), ("切", "既定"))[i]: rec(組=G, 問題=n, 腕=a, 回=i, **root(n, **(dict(ENOMOTO_XO_MIP_CLEANUP_HINT="0") if a == "切" else {})))
if G == "cold":
    for n in ("neos-3216931-puriri", "atlanta-ip", "map10"):
        for a in ("診断なし", "診断あり"): rec(組=G, 問題=n, 腕=a, **lp(f"{L}/{n}.mps", "simplex", V0, **(dict(ENOMOTO_DEBUG_EXT_ITERS="1") if a == "診断あり" else {})))
