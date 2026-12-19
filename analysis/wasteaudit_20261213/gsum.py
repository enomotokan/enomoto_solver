"""gsample の出力の集計: python gsum.py 出力 [上位の数]。スレッドごとの止まっていない (待ちでない) スタックの、葉に近い当方の関数を数える"""
import re, sys, collections
txt = open(sys.argv[1]).read(); top = int(sys.argv[2]) if len(sys.argv) > 2 else 40
IDLE = ("futex", "syscall", "nanosleep", "epoll", "pthread_cond", "sched_yield", "__GI___poll", "clock_nanosleep", "wait")
own = collections.Counter(); incl = collections.Counter(); n = 0
for th in re.split(r"\nThread ", txt):
    fr = re.findall(r"^#\d+\s+(?:0x[0-9a-f]+ in )?(\S+)", th, re.M)
    if not fr: continue
    if any(k in fr[0] for k in IDLE) or (len(fr) > 1 and any(k in fr[1] for k in IDLE) and "rayon" in th): continue
    n += 1
    def clean(f): 
        f = re.sub(r"::h[0-9a-f]{16}$", "", f); return f
    ours = [clean(f) for f in fr if "enomoto" in f or "_core::" in f]
    if ours: own[ours[0]] += 1
    for f in set(clean(x) for x in fr[:25]): incl[f] += 1
print("busy thread-samples", n)
print("-- 当方の一番深い関数 (自分) --")
for f, c in own.most_common(top): print(f"{c:5d} {100*c/max(n,1):5.1f}% {f[:150]}")
print("-- 当方の関数を含む割合 (包含) --")
inc2 = collections.Counter()
for th in re.split(r"\nThread ", txt):
    fr = re.findall(r"^#\d+\s+(?:0x[0-9a-f]+ in )?(\S+)", th, re.M)
    if not fr or any(k in fr[0] for k in IDLE): continue
    seen = set()
    for f in fr:
        f = re.sub(r"::h[0-9a-f]{16}$", "", f)
        if "_core::" in f and f not in seen:
            seen.add(f); inc2[f] += 1
for f, c in inc2.most_common(top): print(f"{c:5d} {100*c/max(n,1):5.1f}% {f[:150]}")
