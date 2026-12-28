"""検査の対照: 既知の誤答例 (kumeu8、真 -60) を run.py と同じ道で各腕に解かせ、judge に通す。わざと壊した結果も見分けるか"""
import json, os, subprocess, sys
from run import ARMS, S, highs
from judge import judge


def load(f):
    L = [l.split() for l in open(f)]; n, m = map(int, L[0]); C = L[1:1 + n]; R = L[1 + n:1 + n + m]
    return ("kumeu8", [float(c[0]) for c in C], [float(c[1]) for c in C], [float(c[2]) for c in C], [len(c) > 3 for c in C],
            [[(int(r[3 + 2 * k]), float(r[4 + 2 * k])) for k in range(int(r[2]))] for r in R], [float(r[0]) for r in R], [float(r[1]) for r in R])


H = os.path.dirname(os.path.abspath(__file__)); lp = load(os.path.join(H, "../../tests/data/lp_bugs/bigm_mip_kumeu8.txt"))
if len(sys.argv) > 1:
    from run import ours
    st, o, x = ours(lp, int(sys.argv[1])); print("R", json.dumps(dict(st=st, o=o, x=x, t=0))); sys.exit()
res = {"highs": dict(zip(("st", "o", "x"), highs(lp)))}
for a, (d, e) in ARMS.items():
    for th in (1, 4):
        if a == "highs": continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | e | dict(PYTHONPATH=f"{S}/{d}", ENOMOTO_MIP_THREADS=str(th))
        o = subprocess.run([sys.executable, "-B", __file__, str(th)], env=env, capture_output=True, text=True).stdout
        res[f"{a}_{th}T"] = json.loads(o.split("R ", 1)[1])
print(judge(lp, res))
g = res["highs"]; x = list(g["x"]); x[0] += 1
print(judge(lp, {"highs": g, "行を壊す": dict(g, x=x), "嘘の実行不能": dict(st="infeasible", o=None, x=None)}))
