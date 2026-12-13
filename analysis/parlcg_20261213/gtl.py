"""gsample の標本を時刻ごとに並べる: python gtl.py 標本 (標本ごとに、忙しいスレッドの数と、その当方の一番深い関数と目印の祖先)"""
import re, sys
IDLE = ("futex", "syscall", "nanosleep", "epoll", "pthread_cond", "sched_yield", "__GI___poll", "clock_nanosleep", "wait")
MARK = ("probe_replace","lcg_probe","probe_sweep","presolve","prechain","PRECHAIN","Fj","localmip","lcg::","prelcg","solve_root","root_lp","separation","merge_parallel","propagate_tag","symmetry","clique")
txt=open(sys.argv[1]).read()
for s in txt.split("=== SAMPLE ")[1:]:
    t=s.split("\n",1)[0]
    busy=[]
    for th in re.split(r"\nThread ", s):
        fr = re.findall(r"^#\d+\s+(?:0x[0-9a-f]+ in )?(\S+)", th, re.M)
        if not fr: continue
        if any(k in fr[0] for k in IDLE) or (len(fr)>1 and any(k in fr[1] for k in IDLE)): continue
        ours=[re.sub(r"::h[0-9a-f]{16}$","",f) for f in fr if "enomoto" in f or "_core::" in f]
        if not ours: continue
        leaf=ours[0].split("::")[-1]
        marks=[]
        for f in ours:
            short=f.split("::")[-1] if "{{closure}}" not in f else f.split("::")[-2]
            if any(m.lower() in f.lower() for m in MARK) and short not in marks: marks.append(short)
        busy.append(leaf+"<"+"<".join(marks[:4]))
    print(t, len(busy), " | ".join(b[:110] for b in busy))
