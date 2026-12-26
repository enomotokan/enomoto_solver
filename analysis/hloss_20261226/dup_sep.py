# 分離 (Solver::separate) の下の標本を、関数の包含と自前の行の葉で並べる
import runpy,sys,collections,re
sys.argv=[sys.argv[0],sys.argv[1],"/tmp/claude-0/s/787853446234/scratchpad/hf/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so","leaf","0"]
g=runpy.run_path("/tmp/claude-0/s/787853446234/scratchpad/perf/lines.py"); ch,fr=g["ch"],g["fr"]
clean=lambda fn: re.sub(r" \(\.llvm.*|<.*?>|::h[0-9a-f]{16}$","",fn)
F=collections.Counter();L=collections.Counter();N=0;Lp=0
for c in ch:
    fs=[(clean(fn).split("::")[-1],s) for a in c if a for fn,s in fr[a]]
    i=next((i for i,(fn,s) in enumerate(fs) if fn=="root_cut_loop_inner"),None)
    if i is None: continue
    N+=1
    if any(fn=="solve_inner" for fn,_ in fs[:i]): Lp+=1; continue
    for x in {fn+"@"+s.split(":")[0].split("/")[-1] for fn,s in fs[:i] if "mip/" in s or "ticks" in s}: F[x]+=1
    k=next(((fn,s) for fn,s in fs[:i] if "mip/" in s),None)
    if k: L[k[0]+" "+k[1]]+=1
print(f"根のカットのループ {100*N/len(ch):.1f}% (うち LP {100*Lp/len(ch):.1f}%)、全標本 {len(ch)}。下はループの LP 以外に対する %")
M=max(1,N-Lp)
for k,v in F.most_common(34): print(f"{100*v/M:5.1f} {k}")
print("-- 行"); [print(f"{100*v/M:5.1f} {k}") for k,v in L.most_common(16)]
