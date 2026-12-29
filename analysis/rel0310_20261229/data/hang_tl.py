"""上限なしで止まることのある塊を、上限 TL 秒を付けて繰り返し解き、返るまでの秒の最大を出す: python3 hang_tl.py TL 回数 (fuzz_switch.py の --wide、種 60340〜60349、4T)"""
import os, sys, time, io, contextlib
TL, N = float(sys.argv[1]), int(sys.argv[2]); os.environ["ENOMOTO_MIP_THREADS"] = "4"
import enomoto_solver as E
f = E.Model.solve; T = []
def solve(self, *a, **k):
    k["time_limit"] = TL; t = time.time(); r = f(self, *a, **k); T.append(time.time() - t); return r
E.Model.solve = solve; P = "/home/user/enomoto_solver/analysis/control30_20261228/fuzz_switch.py"; src = compile(open(P).read(), P, "exec")
for _ in range(N):
    sys.argv = [P, "10", "60340", "--wide"]
    try: exec(src, {"__name__": "__main__", "__file__": P})
    except SystemExit: pass
print("HANGTL 求解", len(T), "上限に当たった", sum(t > .95 * TL for t in T), "最大の秒", round(max(T), 2))
