"""1T の決定性の確かめ: fuzz_smallcoef の 10 種 (highsfix の determinism.out と同じ種) と fuzz_objint の 10 種を、別々のプロセスで 2 回ずつ解き、
状態・目的値・ノード数がそろうかを見る。使い方 (リポジトリの根から): python analysis/objint159_20261211/det.py"""
import os, subprocess, sys
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env["ENOMOTO_MIP_THREADS"] = "1"
SC = [28, 61, 127, 218, 287, 340, 576, 1111, 1463, 1960]
OI = [3, 17, 52, 101, 159, 233, 418, 640, 777, 951]
def one(kind, s):
    if kind == "sc":
        code = f"import sys; sys.argv=['x','0']; sys.path.insert(0,'analysis/highsfix_20261211'); import fuzz_smallcoef as F; r=F.ours(F.gen({s})); print('RESULT', r[:2])"
    else:
        code = f"import sys; sys.path.insert(0,'analysis/objint_20261112'); import fuzz_objint as F; r=F.ours(F.gen({s})); print('RESULT', r[:2], F.NODES[-1])"
    out = subprocess.run([sys.executable, "-c", code], cwd=R, env=env, capture_output=True, text=True).stdout
    return [l for l in out.splitlines() if l.startswith("RESULT")][-1:]
bad = 0
for kind, seeds in (("sc", SC), ("oi", OI)):
    for s in seeds:
        a, b = one(kind, s), one(kind, s)
        same = a == b and a
        bad += not same
        print(kind, s, "same" if same else "DIFF", a, "" if same else b, flush=True)
print("決定性: 食い違い", bad, "/", len(SC) + len(OI))
