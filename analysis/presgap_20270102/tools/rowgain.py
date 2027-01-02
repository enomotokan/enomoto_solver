# 数えの途中の集計: 段ごとの当たりの問題数と、LP の伸び (最適値までの隙間に対する割合)
import json,re,glob
S='/tmp/claude-0/s/899415427383/scratchpad/'; sol={}
for f in glob.glob('/home/user/enomoto_solver/**/miplib2017-v*.solu',recursive=True)+glob.glob(S+'*.solu'):
    for l in open(f):
        w=l.split()
        if len(w)==3 and w[0] in('=opt=','=best='): sol[w[1]]=float(w[2])
R=[json.loads(l) for l in open(S+'row.jsonl') if l.startswith('{')]; ok=[r for r in R if 's3' in r]; print('全',len(R),'数えた',len(ok),'solu',len(sol))
for k,g in (('1',lambda r:r['s1']['hit1']),('2',lambda r:r['s2']['hit2']),('3',lambda r:r['s3']['hit'])):
    h=[r for r in ok if (g(r) or 0)>0]; L=[]
    for r in h:
        z,z0,o=r.get('lp'+k),r.get('lp'),sol.get(r['p'])
        if z is not None and z0 is not None and o is not None and abs(z-z0)>1e-6*(1+abs(z0)): L.append((r['p'],round(100*(z-z0)/(o-z0),1) if abs(o-z0)>1e-9 else None))
    print('段',k,'当たり',len(h),'LP が動いた',L,'LP 不明',[r['p'] for r in h if r.get('lp'+k) is None])
import statistics as st
print('候補の数の中央値',st.median(r['cand'] for r in ok),'段1 の秒の最大',max(r['s1']['t1'] or 0 for r in ok),'段3 1 行の秒の中央値',st.median(r['s3']['t']/max(1,r['s3']['seen']) for r in ok))
