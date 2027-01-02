"""既存のログ (gz・平文) のうち LCGTHREAD の closed_at がある求解を全部拾う: python3 scan.py 出力.jsonl"""
import gzip,json,os,re,sys
from multiprocessing import Pool
R='/home/user/enomoto_solver'
T=re.compile(rb'\((\d+\.\d+)s\)')
def one(f):
    try:
        b=gzip.open(f).read() if f.endswith('.gz') else open(f,'rb').read()
    except Exception: return None
    if b'LCGTHREAD: {' not in b: return None
    L=[json.loads(x) if x.endswith(b'}') else None for x in re.findall(rb'LCGTHREAD: (\{[^\n]*)',b.replace(b'NaN',b'null').replace(b'inf,',b'null,'))] if True else []
    L=[x for x in L if x]
    if not L: return ('n',f)
    ts=[float(x) for x in T.findall(b)]
    res=None
    for l in b.splitlines():
        if l.startswith(b'{') and b'"status"' in l:
            try: res=json.loads(l)
            except Exception: pass
    ks=re.findall(rb'"lcg_closed": \{[^}]*\}|"lcg_out": \{[^}]*\}',b)
    return ('y',dict(f=os.path.relpath(f,R),cl=[x.get('closed_at') for x in L],end=max(ts) if ts else None,res={k:res.get(k) for k in('status','time','objective','bound')} if res else None,ks=[k.decode() for k in ks],closestop=b'CLOSESTOP' in b))
def safe(f):
    try: return one(f)
    except Exception as e: return ('e',f+' '+repr(e)[:80])
if __name__=='__main__':
    F=[os.path.join(d,x) for t in('analysis','benchmarks','reports') for d,_,xs in os.walk(f'{R}/{t}') for x in xs if x.endswith(('.gz','.log','.err','.txt','.out')) and '.mps' not in x]
    c=dict(y=0,n=0,e=0)
    with Pool(2) as P, open(sys.argv[1],'w') as o:
        for r in P.imap_unordered(safe,F,64):
            if r:
                c[r[0]]+=1
                if r[0]=='y': o.write(json.dumps(r[1])+'\n')
                elif r[0]=='e' and c['e']<4: print(r)
    print(len(F),c)
