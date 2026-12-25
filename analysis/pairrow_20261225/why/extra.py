"""入だけにある組・切だけにある組の中身: extra.py <問題>。列の形 (持つ行の数・目的の係数)、組の 2 列が一緒に出る行の種類と長さ、文字の符号"""
import sys,collections
S='/tmp/claude-0/s/096189777443/scratchpad/why/'; p=sys.argv[1]
def load(a):
    E=set();R=[];C=[]
    for l in open(f'{S}dump_{p}_{a}.txt'):
        t=l.split()
        if t[0]=='E': E.add((int(t[1]),int(t[2])))
        elif t[0]=='R': R.append((float(t[2]),float(t[3]),{int(x.split(':')[0]):float(x.split(':')[1]) for x in t[4:]}))
        else: C.append((t[2]=='true',float(t[3]),float(t[4]),float(t[5])))
    return E,R,C
E0,R,C=load('0'); E1,R1,_=load('1'); En,_,_=load('ecn'); print('行が同じ',R==R1,'組 切/入/ecn',len(E0),len(E1),len(En))
def kind(i):
    lo,up,r=R[i]; fr=[j for j in r if C[j][1]<C[j][2]]; nc=sum(not C[j][0] for j in fr)
    k='等式' if lo==up else '不等式'; return k+(' 0-1だけ' if nc==0 else ' 連続入り')+(' 係数±1' if all(abs(r[j])==1 for j in fr) else '')
inc=collections.defaultdict(set)
for i,(_,_,r) in enumerate(R):
    for j in r: inc[j].add(i)
def desc(n,D):
    if not D: print(n,0); return
    k=collections.Counter(); L=[]; sg=collections.Counter(); cols=collections.Counter(); g=collections.Counter()
    for a,b in D:
        i,j=a//2,b//2; sg['真真' if a%2==0 and b%2==0 else '真偽' if a%2!=b%2 else '偽偽']+=1; sh=inc[i]&inc[j]; cols[i]+=1; cols[j]+=1
        if not sh: k['同じ行なし']+=1
        else:
            m=min(sh,key=lambda x:len(R[x][2])); k[kind(m)]+=1; L.append(len(R[m][2]))
        g[tuple(sorted((tuple(sorted(kind(x) for x in inc[i]))[:3],tuple(sorted(kind(x) for x in inc[j]))[:3])))]+=1
    L.sort(); c=sorted(cols.values())
    print(n,len(D),dict(sg),'共通の行:',dict(k),'その行の長さ 中央',L[len(L)//2] if L else '-','最大',L[-1] if L else '-','| 触る列',len(cols),'1 列あたり 中央',c[len(c)//2],'最大',c[-1])
desc('入だけ',E1-E0); desc('切だけ',E0-E1); desc('ecn だけ (切と比べて)',En-E0); desc('切だけ (ecn と比べて)',E0-En); desc('入だけ (ecn と比べて)',E1-En)
