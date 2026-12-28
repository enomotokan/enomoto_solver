"""候補 (libY) と 0.3.8 の fuzz の食い違いを、有理数だけの分枝限定で仕分ける。行の緩め 0 と契約の幅 (1e-6 + 8ε Σ|a|max|x|) の 2 段。
誤答 = 緩め 0 の最適値より悪い optimal。良すぎ = 契約の幅で緩めた最適値より良い optimal。python3 exY.py 種類"""
import json,glob,sys
from fractions import Fraction as F
from concurrent.futures import ProcessPoolExecutor
R='/home/user/enomoto_solver/'; sys.path[:0]=[R+'analysis/widecoef_20261224/exact032']; import exbb
kind=sys.argv[1]; Q=R+{'wide':'scripts/lp_fuzz_wide.py','small':'analysis/highsfix_20261211/fuzz_smallcoef.py'}[kind]
g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0],Q,'exec'),g)
B='/tmp/claude-0/s/690987479085/scratchpad/bf/fzY/'; D={}
for v in(0,1):
    for t in(1,4):
        for f in glob.glob(f'{B}{v}_{kind}_{t}_*.jsonl'):
            for l in open(f):
                if l.startswith('{'):
                    r=json.loads(l)
                    if r['kind']!='summary' and 'badpt' not in r: D.setdefault(r['seed'],{})[(v,t)]=(r['status'],r['obj'])
def one(s):
    if kind=='small': L,x0=g['gen'](s,True)
    else:
        lo,up,it,c,R_=g['gen'](s,True); L=(lo,up,c,it,[r[0] for r in R_],[r[1] for r in R_],[r[2] for r in R_])
    lo,up,c,it,rows,l,u=L
    if any(abs(v)==float('inf') for v in list(lo)+list(up)): return s,None,None
    W=[F(1,10**6)+8*F(2)**-52*sum(abs(F(v))*max(abs(F(lo[j])),abs(F(up[j]))) for j,v in r) for r in rows]
    o=[]
    for ef in (lambda i:0, lambda i:W[i]):
        try: q=exbb.solve(L,ef,tl=40); o.append((q[0],None if q[1] is None else float(q[1])))
        except Exception as e: o.append(('例外 '+repr(e)[:60],None))
    return s,o[0],o[1]
if __name__=='__main__':
    cnt={}
    with ProcessPoolExecutor(2) as ex:
        for s,a,b in ex.map(one,sorted(D)):
            for k,(st,ob) in D[s].items():
                tol=lambda v:1e-6*(1+abs(v))
                if a is None: c='上下限が無限'
                elif st!='optimal': c='結論なし'
                elif a[0]=='証明' and a[1] is not None and ob>a[1]+tol(a[1]): c='誤答'
                elif a[0]=='証明' and a[1] is not None and abs(ob-a[1])<=tol(a[1]): c='厳密な最適'
                elif b[0]=='証明' and b[1] is not None and ob<b[1]-tol(b[1]): c='良すぎ'
                elif a[0]!='証明' or b[0]!='証明': c='未証明'
                elif a[1] is None: c='厳密には実行不能'
                else: c='契約の幅の内側'
                cnt.setdefault(k,{}).setdefault(c,[]).append(s)
                if c in('誤答','良すぎ','未証明'): print(k,s,c,st,ob,a,b,flush=True)
    for k in sorted(cnt): print('##',k,{c:len(v) for c,v in cnt[k].items()})
