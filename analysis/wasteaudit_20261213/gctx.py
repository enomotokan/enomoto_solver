"""python gctx.py 出力 関数の名前の一部 [深さ]: その関数を含む忙しいスタックの、当方の親の連なりを数える"""
import re, sys, collections
txt = open(sys.argv[1]).read(); key = sys.argv[2]; dep = int(sys.argv[3]) if len(sys.argv) > 3 else 5
IDLE = ("futex", "syscall", "nanosleep", "epoll", "pthread_cond", "sched_yield", "clock_nanosleep")
c = collections.Counter()
for th in re.split(r"\nThread ", txt):
    fr = [re.sub(r"::h[0-9a-f]{16}$", "", f) for f in re.findall(r"^#\d+\s+(?:0x[0-9a-f]+ in )?(\S+)", th, re.M)]
    if not fr or any(k in fr[0] for k in IDLE): continue
    ours = [f for f in fr if "_core::" in f]
    idx = [i for i, f in enumerate(ours) if key in f]
    if not idx: continue
    i = idx[0]
    c[" <- ".join(x.split("::")[-1][:45] if "{closure" not in x else x.split("::")[-3][:30] + "::cl" for x in ours[i:i + dep])] += 1
for k, v in c.most_common(8): print(f"{v:4d} {k}")
