"""Python の 2 スレッドで同時に解いた時、単独と道筋が同じか: concur.py 本命(カンマ区切り) 相手(カンマ区切り、空なら単独) [相手のスレッド数]
本命を主のスレッドで順に解く間、相手の種を別のスレッドで繰り返し解く。出力は 種 [状態, 値, ノード, 反復]。"""
import sys, threading
sys.path.insert(0, '/home/user/enomoto_solver/scripts')
import lp_fuzz_wide as W, enomoto_solver.model as M
real = M._core
loc = threading.local()
name = 'Model' if hasattr(real, 'Model') else 'PyModel'
class Spy:
    def __init__(s, *a, **k): s.__dict__['_m'] = getattr(real, name)(*a, **k)
    def __getattr__(s, k): return getattr(s._m, k)
    def solve(s, *a, **k): loc.r = r = s._m.solve(*a, **k); return r
class Core:
    def __getattr__(s, k): return Spy if k == name else getattr(real, k)
M._core = Core()
main = [int(v) for v in sys.argv[1].split(',')]; other = [int(v) for v in sys.argv[2].split(',') if v] if len(sys.argv) > 2 else []
stop = threading.Event(); cnt = [0]
def bg():
    while not stop.is_set():
        for s in other:
            if stop.is_set(): return
            W.ours(W.gen(s, True)); cnt[0] += 1
t = threading.Thread(target=bg)
if other: t.start()
for s in main:
    n0 = cnt[0]; W.ours(W.gen(s, True)); r = loc.r
    print(s, [r['status'], r['objective'], r['nodes'], r['lp_iterations']], flush=True)
    print(s, '相手の求解', cnt[0] - n0, file=sys.stderr)
stop.set()
