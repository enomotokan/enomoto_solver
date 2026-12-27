import os,glob,gzip
S='/tmp/claude-0/s/791432708103/scratchpad/'
seen={}
for d in ['mb','coll','un','hit','hv','c240']:
    for f in glob.glob(S+d+'/*.mps*'):
        seen.setdefault(os.path.basename(f).split('.mps')[0],f)
def one(f):
    obj=None; sec=''; isint=False; got=None; gi=False
    with (gzip.open(f,'rt',errors='replace') if f.endswith('.gz') else open(f,errors='replace')) as h:
        for l in h:
            if l[0] in '*\n': continue
            if l[0]!=' ':
                sec=l.split()[0]
                if sec in('RHS','BOUNDS','ENDATA','RANGES'): break
                continue
            t=l.split()
            if sec=='ROWS':
                if t[0]=='N' and obj is None: obj=t[1]
            elif sec=='COLUMNS':
                if 'MARKER' in l: isint='INTORG' in l; continue
                for k in range(1,len(t)-1,2):
                    if t[k]==obj and float(t[k+1])!=0:
                        if got not in(None,t[0]): return None
                        got,gi=t[0],isint
    if got is None or gi: return None
    # BOUNDS での整数の指定
    with (gzip.open(f,'rt',errors='replace') if f.endswith('.gz') else open(f,errors='replace')) as h:
        sec=''
        for l in h:
            if l[0]!=' ': sec=(l.split() or [''])[0]; continue
            if sec=='BOUNDS':
                t=l.split()
                if t[0] in('BV','LI','UI','FX') and got in t[1:3]: return None
    return got
sole=[(n,f) for n,f in sorted(seen.items()) if one(f)]
p58=[x.strip() for x in open(S+'p58.lst')]; c240=set(open(S+'c240/names').read().split())
un={os.path.basename(f)[:-4] for f in glob.glob(S+'un/*.mps')}|{'neos-4413714-turia','neos-4532248-waihi'}
print('全',len(seen),'1 列',len(sole),'P58',sum(n in p58 for n,_ in sole),'/',sum(n in seen for n in p58),'240',sum(n in c240 for n,_ in sole),'/',sum(n in seen for n in c240))
print('28 にない:',[n for n,_ in sole if n not in un]); print('28 のうち:',[n for n,_ in sole if n in un])
