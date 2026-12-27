"""既定の求解器が終わらない問題 (fuzz_ip.py の seed 100946・111130) を、行と列を減らして縮める。
使い方: python3 min_loop.py 作業木 seed。解けない = 3 秒 (ENOMOTO_ の札なし、1T) で終わらない、かつ HiGHS は Infeasible"""
import os, sys, time, signal
wt, seed = sys.argv[1], int(sys.argv[2]); here = os.path.dirname(os.path.abspath(__file__))
src = open(here + "/fuzz_ip.py").read().split('os.environ["ENOMOTO_MIP_THREADS"]')[0]
sys.argv = ["x", wt, "1"]; __file__ = here + "/fuzz_ip.py"; exec(src)
os.environ.pop("ENOMOTO_MIP_LOG"); os.environ["ENOMOTO_MIP_THREADS"] = "1"
def hangs(lp):
    if highs(lp)[0] != "Infeasible": return False
    pid = os.fork()
    if pid == 0:
        n = os.open("/dev/null", os.O_WRONLY); os.dup2(n, 1); os.dup2(n, 2)
        try: ours(lp)
        finally: os._exit(0)
    t = time.time()
    while time.time() - t < 3:
        if os.waitpid(pid, os.WNOHANG)[0]: return False
        time.sleep(0.005)
    os.kill(pid, signal.SIGKILL); os.waitpid(pid, 0); return True
def drop_row(lp, i): return (*lp[:4], *[v[:i] + v[i + 1:] for v in lp[4:]])
def drop_col(lp, j):  # 下限に固定して消す
    lo, up, c, it, rows, rl, ru = lp; v = lo[j]
    s = [sum(a for k, a in r if k == j) * v for r in rows]
    return (*[x[:j] + x[j + 1:] for x in (lo, up, c, it)], [[(k - (k > j), a) for k, a in r if k != j] for r in rows], [a - b for a, b in zip(rl, s)], [a - b for a, b in zip(ru, s)])
lp = gen(seed); assert hangs(lp); ch = True
while ch:
    ch = False
    for f, n in ((drop_row, 4), (drop_col, 0)):
        i = 0
        while i < len(lp[n]):
            q = f(lp, i)
            if all(q[4]) and hangs(q): lp = q; ch = True
            else: i += 1
print("lo", lp[0], "\nup", lp[1], "\nc", lp[2]); [print(*r) for r in zip(*lp[4:])]
