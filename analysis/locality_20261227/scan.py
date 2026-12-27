import re,os,json,math
S="/tmp/claude-0/s/787853446234/scratchpad"; D={}
for p in sorted(os.listdir(S+"/sc")):
    s=open(f"{S}/sc/{p}").read()
    m=re.search(r"rows (\d+), nonzeros (\d+), scatter ([\d.]+) -> ([\d.]+)",s); t=re.search(r"engine:.*?\(([\d.]+)s,",s)
    if m: D[p]=(int(m[1]),int(m[2]),float(m[3]),float(m[4]),float(t[1]) if t else 0)
x1=[p for p in D if "__" not in p]; q=[p for p in D if "__q" in p]
def qs(v): v=sorted(v); return [round(v[int(k*(len(v)-1))],3) for k in(0,.1,.25,.5,.75,.9,1)]
for n,g in(("x1",x1),("q",q)):
    print(n,len(g),"orig",qs([D[p][2] for p in g]),"rcm",qs([D[p][3] for p in g]),"diff",qs([D[p][2]-D[p][3] for p in g]))
T={}
for f in("form_b.jsonl","form_b_x1.jsonl"):
    for r in map(json.loads,open("/home/user/enomoto_solver/analysis/locality_20261227/"+f)): T.setdefault((f,r["problem"],r["arm"]),[]).append(r["probe"])
print("測った問題: 問題 行 要素 元 近い順 B1/B0")
for (f,p,a) in T:
    if a=="B0" and p in D and min(T[f,p,a])>.15: print(f[6:9],p,*D[p][:4],round(min(T[f,p,"B1"])/min(T[f,p,a]),3))
