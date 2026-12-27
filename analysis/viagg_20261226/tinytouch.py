"""TINYCOEF が行に触る MPS を数える: python3 tinytouch.py python の置き場 並列 MPS... 。入口の処理のログだけを見るので求解は 0.1 秒で切る。
触らなければ元の行がそのまま渡り、道筋は札なしと同じ"""
import os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
W = "import sys\nfrom enomoto_solver import Model\nm = Model(); m.readModel(sys.argv[1]); print('READ', file=sys.stderr, flush=True); m.solve(time_limit=0.1, threads=1)"
def one(f):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=sys.argv[1], ENOMOTO_TINYCOEF="1", ENOMOTO_MIP_LOG="1", OPENBLAS_NUM_THREADS="1")
    try: q = subprocess.run([sys.executable, "-c", W, f], env=env, capture_output=True, text=True, errors="replace", timeout=300); e, late = q.stderr, False
    except subprocess.TimeoutExpired as x: e, late = (x.stderr or b"").decode(errors="replace"), True
    return os.path.basename(f), re.findall(r"TINYCOEF: .*", e), "READ" in e and ("MIP" in e or not late)
with ThreadPoolExecutor(int(sys.argv[2])) as ex: R = list(ex.map(one, sys.argv[3:]))
print("問題", len(R), "入口を通った", sum(r[2] for r in R), "触った", [(p, l) for p, l, _ in R if l], "通っていない", [p for p, _, o in R if not o])
