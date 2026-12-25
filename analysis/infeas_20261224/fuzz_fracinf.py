"""解のない、分母のある問題の fuzz: 前処理だけの「実行不能」を確かめる (INFCHK_PRE) 手間と、確かめた後も「実行不能」のままかを見る。
    python3 fuzz_fracinf.py 問題数 [開始の種]
fuzz_frac.py の問題の等式 1 本の右辺を、刻み (1 / 分母) の半分だけずらす。連続列は整数列にするので、その行は整数の点で決して満たせない (必ず実行不能)。
同じ問題を INFCHK_PRE=0 と既定で解く (環境変数は呼ぶ側で付ける)。"""
import os, sys, tempfile, time
from math import lcm
import fuzz_frac as f


def gen(seed):
    up, it, x0, c, rows = f.gen(seed)
    for k, (r, l, u) in enumerate(rows):
        if l is not None and l == u:
            d = lcm(*[v.denominator for _, v in r]); q = l + f.F(1, 2 * d)
            if float(q - l) > 1e-4 * max(1.0, abs(float(l)) * 1e-6):   # 許容の内のずれは使わない
                rows[k] = (r, q, q)
                return up, [True] * len(up), c, rows
    return None


if __name__ == "__main__":
    N, st = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 0
    os.environ["ENOMOTO_MIP_LOG"] = "1"
    keep = os.dup(2); n = chk = 0; tot = 0.0; odd = []; slow = []
    for s in range(st, st + N):
        g = gen(s)
        if g is None: continue
        n += 1; t = tempfile.TemporaryFile(mode="w+", errors="replace"); os.dup2(t.fileno(), 2)
        t0 = time.time(); r, z = f.ours(*g); w = time.time() - t0; os.dup2(keep, 2); t.seek(0)
        chk += "MIP: INFCHK:" in t.read(); tot += w
        if w > 2: slow.append((s, round(w, 1)))
        if r != "infeasible": odd.append((s, r))
    print(f"done {n} 問、確かめで解き直し {chk}、秒の和 {tot:.1f}、実行不能でない {len(odd)} {odd[:15]}、2 秒超 {slow[:10]}")
