"""fuzz の台本を、Model.solve の後ごとにプロセスのスレッド数 (/proc/self/task) を数えながら回す:
python thrend.py 台本 [台本の引数...]。終わりに標準エラーへ THREADS-END を出す。
- base: 最初の求解の後の数 (rayon の大域のプールなど、一度立てば残るものを含む)
- max: 求解の後の数の最大、last: 最後の求解の後の数、end: 終わりに 2 秒待った後の数
- seen: Model.solve に渡ったスレッド数ごとの回数 (thrcheck.py と同じ)
補助スレッドが漏れると、求解のたびに数が増え、max・end が base より大きくなる。"""
import collections, os, runpy, sys, time
import enomoto_solver.model as m
seen = collections.Counter(); counts = []; orig = m.Model.solve
def nthr():
    return len(os.listdir("/proc/self/task"))
def solve(self, *a, **k):
    seen[k.get("threads", a[5] if len(a) > 5 else None)] += 1
    try:
        return orig(self, *a, **k)
    finally:
        counts.append(nthr())
m.Model.solve = solve
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    time.sleep(2)
    print("THREADS-END", {"solves": len(counts), "base": counts[0] if counts else None, "max": max(counts) if counts else None,
                          "last": counts[-1] if counts else None, "end": nthr(), "seen": dict(seen)}, file=sys.stderr, flush=True)
