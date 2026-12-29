"""MIPLIB の collection から「目的の列 (0-1 でない) が箱の容量を決める」問題を、元の MPS の形だけで探す"""
import re,sys,gzip,json,urllib.request,collections,concurrent.futures as cf
from pathlib import Path
M=Path(sys.argv[1]); s=(M/'tag_collection.html').read_text(); P=json.loads(Path('/home/user/enomoto_solver/analysis/binpackcut_20261229/problems.json').read_text()); seen=set(P['all'])
T=[]
for r in re.findall(r'<tr class="(?:odd|even)">(.*?)</tr>',s,re.S):
    c=[re.sub('<[^>]+>','',x).strip() for x in re.findall(r'<td[^>]*>(.*?)</td>',r,re.S)]
    T.append(c)
E=[c for c in T if 'set_partitioning' in c[11] and int(c[4])+int(c[5])>0 and int(c[7])<=500000]
print(len(T),len(E),file=sys.stderr)
def scan(p):
    sec='';ty={};R=collections.defaultdict(list);rhs={};obj=None;im=False;I=set();UB={};LB={};mx=False
    for l in gzip.open(p,'rt',errors='replace'):
        if l[0]=='*' or not l.strip(): continue
        t=l.split()
        if l[0] not in ' \t': sec=t[0]; mx|=('MAX' in l); continue
        if sec=='OBJSENSE': mx|='MAX' in l
        elif sec=='ROWS':
            ty[t[1]]=t[0]
            if t[0]=='N' and obj is None: obj=t[1]
        elif sec=='COLUMNS':
            if "'MARKER'" in l: im="INTORG" in l; continue
            if im:I.add(t[0])
            for a,b in zip(t[1::2],t[2::2]): R[a].append((t[0],float(b)))
        elif sec=='RHS':
            if len(t)%2==0: t=['r']+t
            for a,b in zip(t[1::2],t[2::2]): rhs[a]=float(b)
        elif sec=='BOUNDS':
            if t[0]=='BV': I.add(t[2]);UB[t[2]]=1
            elif t[0] in('UP','UI','FX') and len(t)>=4: UB[t[2]]=float(t[3]); 
            if t[0] in('LI','UI'): I.add(t[2])
            if t[0] in('LO','FX','LI') and len(t)>=4: LB[t[2]]=float(t[3])
    isb=lambda j: j in I and UB.get(j,1)==1 and LB.get(j,0)==0
    part=set(); 
    for r,k in ty.items():
        v=R[r]
        if k=='E' and len(v)>1 and all(isb(j) for j,_ in v) and len({a for _,a in v})==1 and v[0][1]==rhs.get(r,0): part|={j for j,_ in v}
    sg=-1 if mx else 1; H={j for j,a in R[obj] if a*sg>0 and not isb(j)}
    q=0;hs=collections.Counter()
    for r,k in ty.items():
        if k not in 'LG' or r==obj: continue
        f=1 if k=='L' else -1; v=[(j,a*f) for j,a in R[r]]
        h=[j for j,a in v if a<0 and j in H]; w=[a for j,a in v if a>0 and j in part]
        if len(h)==1 and len(w)>1 and len(set(w))>1: q+=1;hs[h[0]]+=1
    return dict(obj=len(R[obj]),H=len(H),bins=q,hcols=len(hs),top=hs.most_common(1)[0][1] if hs else 0,part=len(part))
def one(c):
    f=M/'dl'/f'{c[0]}.mps.gz'
    try:
        if not f.exists():
            with urllib.request.urlopen(f'https://miplib.zib.de/WebData/instances/{c[0]}.mps.gz',timeout=100) as u: f.write_bytes(u.read())
        return c,scan(f)
    except Exception as e: return c,repr(e)
if __name__=='__main__':
    with cf.ProcessPoolExecutor(4) as ex:
        for c,r in ex.map(one,E):
            if isinstance(r,str) or r['bins']>=2: print(c[0],'済' if c[0] in seen else '新',c[1],'v',c[2],'nz',c[7],c[9],'opt',c[10],r,flush=True)
    print('END')
