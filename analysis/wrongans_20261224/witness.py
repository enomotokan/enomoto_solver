#!/usr/bin/env python3
"""広い係数の fuzz の種で、HiGHS の点 (整数は固定し、連続列は有理数の LP で厳密に解き直したもの) を ENOMOTO_DEBUG_PRESOLVE_WITNESS に
持たせて当方を走らせ、前処理のどの段で行・境界がその点を初めて破るかを出す。使い方: WIDE_EQ=all python3 witness.py 種 [ENV=値 ...]"""
import os, subprocess, sys
from fractions import Fraction as F
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exactfix as ef
fw = ef.fw


def point(seed):
    p = fw.gen(seed, True)
    cap, v0, best = [], fw.viol, None
    fw.viol = lambda p, x, tol: (cap.append(list(x)), v0(p, x, tol))[1]
    for strict in (False, True):
        cap.clear(); fw.highs(p, strict)
        if cap:
            r = ef.fixed_lp(p, [float(round(v)) if i else v for v, i in zip(cap[0], p[2])], True)
            if r[0] == "optimal" and (best is None or r[1] < best[1]): best = r
    fw.viol = v0
    return best


if __name__ == "__main__":
    if sys.argv[1] == "--run":
        print("当方:", *fw.ours(fw.gen(int(sys.argv[2]), True))[:2])
        sys.exit()
    _, z, x = point(int(sys.argv[1]))
    print("厳密な点の目的値", z)
    env = dict(os.environ, ENOMOTO_DEBUG_PRESOLVE_WITNESS=",".join(repr(float(v)) for v in x), ENOMOTO_DEBUG_PRESOLVE_INFEAS="1", ENOMOTO_MIP_LOG="1")
    env.update(a.split("=", 1) for a in sys.argv[2:])
    r = subprocess.run([sys.executable, __file__, "--run", sys.argv[1]], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    last = None
    for l in r.splitlines():
        if l.startswith("WITNESS"):  # 破れの中身が前の段と同じ行は省く
            k = l.split(":", 1)[1]
            if k == last: continue
            last = k
        if l.startswith(("WITNESS", "WITROW", "PROP_INFEAS", "当方", "Result", "Presolve")): print(l[:int(os.environ.get("W", "420"))])
