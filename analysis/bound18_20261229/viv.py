"""(先に g++ -O2 -o viv viv.cpp、環境変数 VIV_BIN で場所を渡す) 節の強化 (viv.cpp) の結果を行に戻して LP を見る: python3 viv.py MPS 回数 [出力.mps]"""
import os, sys, subprocess, time, collections
from mlib import *
f=sys.argv[1]; h=load(f); a=arrays(h); R=rows_of(a); B=(a['integ']==1)&(a['lb']>=0)&(a['ub']<=1); t0=time.time()
use=[i for i,(c,v) in enumerate(R) if B[c].all()]; cl=lambda x:max(-1e9,min(1e9,float(x)))
s=[f"{a['n']} {len(use)}"]+[f"{len(R[i][0])} {cl(a['rl'][i])} {cl(a['ru'][i])} "+" ".join(f"{j} {x:g}" for j,x in zip(R[i][0].tolist(),R[i][1])) for i in use]
q=subprocess.run([os.environ.get("VIV_BIN","/tmp/claude-0/s/353909970205/scratchpad/viv"),sys.argv[2]],input="\n".join(s),capture_output=True,text=True); print(q.stderr,round(time.time()-t0,1),'s',flush=True)
conf={}; C=[]; nf=0
for l in q.stdout.splitlines():
    w=l.split(); k=w[0]
    if k=='F': h.changeColBounds(int(w[1]),float(w[2]),float(w[2])); nf+=1
    elif k=='C': C.append((int(w[1]),[int(x) for x in w[2:]]))
    elif k=='P': conf[int(w[1])]=set(map(int,w[2:]))
    else: print(l)
E=set((i,j) for i,z in conf.items() for j in z); ok=lambda i,j:(i,j) in E or (j,i) in E
nr=0; seen=set(); dele=[]
for i,(c,v) in enumerate(R):
    if len(c)>2 and B[c].all() and np.all(np.abs(v)==1):
        for sg,hi in ((1,a['ru'][i]),(-1,-a['rl'][i])):
            lo=a['rl'][i] if sg==1 else -a['ru'][i]
            if abs(hi)<1e-9 and lo<-1e20 and (sg*v>0).sum()==1: dele.append(i)
h.deleteRows(len(dele),np.array(dele,dtype=np.int32)); print('消した節の行',len(dele)); INF=highspy.kHighsInf; full={}
# 組 (Σ_S<=2) ごとに極大クリーク
G=[c.tolist() for i,(c,v) in enumerate(R) if a['ru'][i]==2 and a['rl'][i]<=0 and (v==1).all() and 2<len(c)<=60]
def cliques(S):
    adj={i:{j for j in S if j!=i and ok(i,j)} for i in S}; out=[]
    def bk(r,p,x):
        if not p and not x: out.append(r); return
        u=max(p|x,key=lambda q:len(adj[q]&p))
        for q_ in list(p-adj[u]): bk(r|{q_},p&adj[q_],x&adj[q_]); p=p-{q_}; x=x|{q_}
    bk(set(),set(S),set()); return out
two=0
zf={int(l.split()[1]) for l in q.stdout.splitlines() if l[0]=='F' and l.split()[2]=='0'}
for S in G:
    S=[j for j in S if j not in zf]
    if len(S)<2: continue
    Q=cliques(S); two+=len(Q)==2 and len(Q[0])+len(Q[1])==len(S)
    for A in Q:
        if len(A)>1:
            D=[j for j in S if j not in A and j not in zf]; k=(tuple(sorted(A)),tuple(sorted(D)))
            if k not in seen: seen.add(k); h.addRow(-highspy.kHighsInf,0.0,len(A)+len(D),np.array(list(A)+D,dtype=np.int32),np.array([1.]*len(A)+[-1.]*len(D))); nr+=1
lift=set()
for A,D in seen: lift|={(i,D) for i in A}
for i,J in C:  # 強めた節が、クリークの行に含まれていれば足さない
    k=((i,),tuple(sorted(J)))
    if (i,k[1]) in lift or k in seen: continue
    seen.add(k); h.addRow(-INF,0.0,1+len(J),np.array([i]+J,dtype=np.int32),np.array([1.]+[-1.]*len(J))); nr+=1
print('固定',nf,'節',len(C),'足した行',nr,'組',len(G),'2 つのクリークに割れる',two,round(time.time()-t0,1),'s',flush=True)
if len(sys.argv)>3: h.writeModel(sys.argv[3])
print('LP 元',lpval(load(f))[:2],flush=True); print('LP 強め',lpval(h,time_limit=600.0),flush=True)
