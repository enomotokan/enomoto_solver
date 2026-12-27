# 指定した関数を含む標本を、根のカットのループの中で、上の mip/・mip_lp の呼び手の列ごとに数える
import runpy,sys,collections,re
key=sys.argv[2]; dep=int(sys.argv[3]); S="/tmp/claude-0/s/787853446234/scratchpad/"
sys.argv=[sys.argv[0],sys.argv[1],S+"hf/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so","leaf","0"]
g=runpy.run_path(S+"perf/lines.py"); ch,fr=g["ch"],g["fr"]
C=collections.Counter()
for c in ch:
    fs=[(fn,s) for a in c if a for fn,s in fr[a]]
    r=next((i for i,(fn,s) in enumerate(fs) if "root_cut_loop_inner" in fn),None)
    if r is None: continue
    i=next((i for i in range(r-1,-1,-1) if re.search(key,fs[i][0])),None)
    if i is None: continue
    C[" < ".join(s.split("/")[-1] for fn,s in fs[i:r+1] if "mip/" in s or "mip_lp" in s or "simplex/" in s)[:200] if dep==0 else " < ".join([s.split("/")[-1] for fn,s in fs[i:r+1] if "mip/" in s or "simplex/" in s][:dep])]+=1
for k,v in C.most_common(14): print(f"{100*v/len(ch):5.2f}% {k}")
