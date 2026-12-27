import os,glob,gzip
S='/tmp/claude-0/s/791432708103/scratchpad/'
seen={}
for d in ['mb','coll','un','hit','hv','c240']:
    for f in glob.glob(S+d+'/*.mps*'):
        seen.setdefault(os.path.basename(f).split('.mps')[0],f)
def lines(f): return gzip.open(f,'rt',errors='replace') if f.endswith('.gz') else open(f,errors='replace')
def one(f):
    """固定済みの列を除いた費用つきの列が、連続の 1 列だけなら、その名前 (ソルバーの objub::sole と同じ見方。前処理の前の問題で)"""
    obj=None; sec=''; isint=False; cols={}; fixed=set(); lo={}; up={}; ints=set()
    with lines(f) as h:
        for l in h:
            if l[0] in '*\n': continue
            if l[0]!=' ': sec=l.split()[0]; continue
            t=l.split()
            if sec=='ROWS':
                if t[0]=='N' and obj is None: obj=t[1]
            elif sec=='COLUMNS':
                if 'MARKER' in l: isint='INTORG' in l; continue
                for k in range(1,len(t)-1,2):
                    if t[k]==obj and float(t[k+1])!=0: cols[t[0]]=isint
            elif sec=='BOUNDS':
                k=t[2] if len(t)>=4 or (t[0] in('FR','MI','PL','BV') and len(t)>=3) else t[1]
                if k not in cols: continue
                v=float(t[-1]) if t[0] not in('FR','MI','PL','BV') else 0.0
                if t[0] in('BV','LI','UI'): ints.add(k)
                if t[0]=='FX': fixed.add(k)
                elif t[0] in('UP','UI'): up[k]=v
                elif t[0] in('LO','LI'): lo[k]=v
                elif t[0]=='MI': lo[k]=float('-inf')
    free=[c for c in cols if c not in fixed and not (c in up and up[c]<=lo.get(c,0.0))]
    return free[0] if len(free)==1 and not cols[free[0]] and free[0] not in ints else None
sole=[(n,f) for n,f in sorted(seen.items()) if one(f)]
p58=[x.strip() for x in open(S+'p58.lst')]; c240=set(open(S+'c240/names').read().split())
un={os.path.basename(f)[:-4] for f in glob.glob(S+'un/*.mps')}|{'neos-4413714-turia','neos-4532248-waihi'}
print('全',len(seen),'1 列',len(sole),'P58',sum(n in p58 for n,_ in sole),'/',sum(n in seen for n in p58),'240',sum(n in c240 for n,_ in sole),'/',sum(n in seen for n in c240))
print('28 にない:',[n for n,_ in sole if n not in un]); print('28 のうち:',[n for n,_ in sole if n in un])
