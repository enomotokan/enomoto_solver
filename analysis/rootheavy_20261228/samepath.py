"""IPM_NORMAL_LB と XO_IPM_RETRY_SAMEPAT の入切で、選ばれる系・反復・目的値が同じかを見る (時刻と、飛ばした側だけが出す行を除いてログを比べる)。
python3 samepath.py <出力.jsonl> lp|mip1 <秒> <同時の本数> MPS…  (lp: 内点法 + クロスオーバーを 1T で、mip1: 分枝限定を 1T で)"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[2]; out, kind, tl, J = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
C = r'''
import sys, json, enomoto_solver as e
M = e.Model(); M.readModel(sys.argv[1])
s = M.solve(threads=1, time_limit=float(sys.argv[2]), **({"lp_solver": "ipm_crossover"} if sys.argv[3] == "lp" else {}))
print("RESULT", s.status, repr(s.objective), getattr(s, "nodes", None))
'''
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; base.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(R / "python"), ENOMOTO_DEBUG_IPM="1", ENOMOTO_DEBUG_CROSSOVER="1", ENOMOTO_MIP_THREADS="1")
if kind == "mip1": base["ENOMOTO_MIP_LOG"] = "1"
ARM = {"new": {}, "old": {"ENOMOTO_IPM_NORMAL_LB": "0", "ENOMOTO_XO_IPM_RETRY_SAMEPAT": "1"}}
def one(f):
    r = {"p": Path(f).stem, "kind": kind}; T = {}
    for a, e in ARM.items():
        t0 = time.time(); q = subprocess.run([sys.executable, "-c", C, f, tl, kind], env=dict(base, **e), capture_output=True, text=True, errors="replace"); r["t_" + a] = round(time.time() - t0, 1)
        L = q.stderr.split("\n"); T[a] = (L, q.stdout[q.stdout.rfind("RESULT"):]); r["res_" + a] = q.stdout[q.stdout.rfind("RESULT"):].strip(); r["rc_" + a] = q.returncode
        r["ipm_" + a] = [l for l in L if re.search(r"^(IpmKkt|AugKkt: (backend|nnz)|NormalKkt: (backend|nnz|too)|IPM factor|CROSSOVER ipm)", l)][:12]
        r["calls_" + a] = sum(1 for l in L if re.search(r"^(AugKkt|NormalKkt): backend", l)); r["skip_" + a] = sum("not built" in l for l in L); r["same_" + a] = sum("not retrying" in l for l in L)
    # 反復の行 (値そのもの) とクロスオーバーの行・分枝限定の根の LP の行を、秒の欄を消して順に比べる (打ち切りのときは短い方の長さまで)
    def norm(l): return re.sub(r"\b(t|total|ftran|btran|rows|update|refactor|time)=[0-9.]+s?|[0-9.]+ ?(ms|s)\b", "T", l)
    N = {a: [norm(l) for l in T[a][0] if re.match(r"IPM it=\d|IPM it |IPM iter|CROSSOVER|MIP: root LP|MIP: node", l) and "not retrying" not in l] for a in T}
    r["diff"] = next(([x, y] for x, y in zip(N["new"], N["old"]) if x != y), None)
    k = min(len(N["new"]), len(N["old"])); r["n_iter_lines"] = [len(N["new"]), len(N["old"])]; r["iter_same"] = N["new"][:k] == N["old"][:k]; r["res_same"] = T["new"][1] == T["old"][1]
    return r
with ThreadPoolExecutor(J) as ex, open(out, "a") as o:
    for r in ex.map(one, sys.argv[5:]):
        o.write(json.dumps(r, ensure_ascii=False) + "\n"); o.flush(); print(r["p"], r["res_same"], r["iter_same"], r["n_iter_lines"], r["calls_new"], r["calls_old"], r["skip_new"], r["same_new"], r["t_new"], r["t_old"], r["res_new"], "" if r["res_same"] else r["res_old"], flush=True)
