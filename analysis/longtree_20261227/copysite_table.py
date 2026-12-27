"""確保の中の呼び出しは飛ばし、最初の自前の行を呼び出し元とする: copysite_table.py <上位> <採取の場所> (版 ef4 の _core.so で行に直す)"""
import collections,glob,subprocess,sys,os
so=glob.glob("/home/user/es_ab/ef4/python/enomoto_solver/_core*.so")[0]
R=[]; A=set()
for f in glob.glob(sys.argv[2]+"/*.txt"):
    p=os.path.basename(f)[:-4]
    for l in open(f):
        v=l.split(); a=[int(x,16) for x in v[1:10] if int(x,16)]; A.update(a); R.append((p,int(v[0]),a,*map(int,v[10:])))
A=sorted(A)
o=subprocess.run(["llvm-symbolizer","--obj="+so,"--demangle","--functions=linkage","--inlines"],input="\n".join(hex(x-1) for x in A)+"\n",capture_output=True,text=True).stdout.strip().split("\n\n")
sym={}
for x,t in zip(A,o):
    L=t.split("\n"); sym[x]=[(L[i],L[i+1]) for i in range(0,len(L)-1,2)]
def own(w): return ("/enomoto_solver/src/" in w or w.startswith("src/")) and ".cargo" not in w and "/library/" not in w and not w.split("/")[-1].startswith("alloc.")
def site(a):
    fr=[x for y in a for x in sym[y]]; al="alloc" if any("mimalloc" in w or "mi_" in f for f,w in fr[:8]) else "直接"
    u=[w.split("/src/")[-1].rsplit(":",1)[0] for f,w in fr if "/enomoto_solver/src/" in w]
    return al,tuple(u[:3])
G=collections.defaultdict(lambda:[0,0,0,collections.Counter()])
for p,k,a,n,by,big in R:
    g=G[(k,)+site(a)]; g[0]+=n; g[1]+=by; g[2]+=big; g[3][p]+=by
for q in sorted({q[:2] for q in G}): print(q, round(sum(g[1] for z,g in G.items() if z[:2]==q)/1e9,1),"GB", round(sum(g[0] for z,g in G.items() if z[:2]==q)/1e6,1),"M回")
for q in sorted(G,key=lambda q:-G[q][1])[:int(sys.argv[1]) if len(sys.argv)>1 else 50]:
    g=G[q]; print("set" if q[0] else "mov",q[1],f"{g[1]/1e9:.2f}GB {g[0]/1e6:.2f}M 平均{g[1]//g[0]} big{g[2]/max(g[1],1):.0%}"," < ".join(q[2])," | ".join(f"{a} {b/1e9:.1f}" for a,b in g[3].most_common(3)))
print("--- ファイル別")
H=collections.defaultdict(lambda:[0,0])
for q,g in G.items():
    f=next((x.split(":")[0] for x in q[2] if not x.startswith("lib.rs")),"?"); h=H[f,q[1]]; h[0]+=g[0]; h[1]+=g[1]
for f,h in sorted(H.items(),key=lambda t:-t[1][1])[:16]: print(*f,f"{h[1]/1e9:.1f}GB {h[0]/1e6:.1f}M回")
print("--- 木の側の上位")
for q in [q for q in sorted(G,key=lambda q:-G[q][1]) if q[2] and next((x for x in q[2] if not x.startswith("lib.rs")),"").startswith("mip")][:22]:
    g=G[q]; print("set" if q[0] else "mov",q[1],f"{g[1]/1e9:.2f}GB {g[0]/1e6:.2f}M"," < ".join(q[2]))
print("--- 確保時のゼロ埋め (最初の自前の行、lib.rs は除く)")
Z=collections.defaultdict(lambda:[0,0,collections.Counter()])
for p,k,a,n,by,big in R:
    if k==1:
        fr=[x for y in a for x in sym[y]]
        if any("mimalloc" in w for f,w in fr[:8]):
            u=[w.split("/src/")[-1].rsplit(":",1)[0] for f,w in fr if "/enomoto_solver/src/" in w and "/src/lib.rs" not in w]
            z=Z[tuple(u[:3])]; z[0]+=n; z[1]+=by; z[2][p]+=by
for q in sorted(Z,key=lambda q:-Z[q][1])[:28]: z=Z[q]; print(f"{z[1]/1e9:.2f}GB {z[0]/1e6:.2f}M"," < ".join(q)," | ".join(f"{a} {b/1e9:.1f}" for a,b in z[2].most_common(2)))
