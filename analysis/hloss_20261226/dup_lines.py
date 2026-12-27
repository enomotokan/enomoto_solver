import subprocess,re,collections,sys,shutil,glob
f=sys.argv[1];P="/usr/lib/linux-tools/6.8.0-163-generic/perf"
so=sys.argv[2];sym=shutil.which("llvm-symbolizer") or glob.glob("/usr/lib/llvm*/bin/llvm-symbolizer")[-1]
D=next(int(m[2],16)-int(m[1],16) for l in subprocess.run(["readelf","-lW",so],capture_output=True,text=True).stdout.splitlines() if (m:=re.match(r"\s+LOAD\s+(0x\w+)\s+(0x\w+).* R E ",l)))
o=subprocess.run([P,"script","-i",f,"-F","ip,sym,symoff,dso,dsoff"],capture_output=True,text=True).stdout
ch=[]
for b in o.split("\n\n"):
    c=[]
    for l in b.splitlines():
        m=re.search(r"\(([^()]*?)\+0x([0-9a-f]+)\)$",l)
        if m and "_core" in m[1]: c.append(int(m[2],16)+D-(1 if c else 0))
        elif l.strip(): c.append(None)
    if c: ch.append(c)
A=sorted({a for c in ch for a in c if a})
r=subprocess.run([sym,"--obj="+so,"--inlines","--demangle"],input="\n".join(map(hex,A))+"\n",capture_output=True,text=True).stdout
fr={}
for a,g in zip(A,r.split("\n\n")):
    L=g.strip().splitlines(); fr[a]=[(L[i],re.sub(r":\d+$","",L[i+1].split("/src/",1)[-1])) for i in range(0,len(L)-1,2)]
n=len(ch);mode=sys.argv[3]
C=collections.Counter()
for c in ch:
    if mode=="leaf":
        k=next((s for a in c[:1] if a for (fn,s) in fr[a] if "mip/" in s or "simplex/" in s),"-"); C[k]+=1
    else:
        fs=[re.sub(r"<.*?>|::h[0-9a-f]{16}$","",fn).split("::")[-1]+"@"+s.split(":")[0].split("/")[-1] for a in c if a for fn,s in fr[a]]
        seen=set(fs)
        for x in seen: C[x]+=1
for k,v in C.most_common(int(sys.argv[4])): print(f"{100*v/n:5.1f}% {k}")
