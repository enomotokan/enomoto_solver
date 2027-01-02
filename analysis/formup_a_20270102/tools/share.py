"""数えの表: 根の LP の伸びを「最適値までの隙間」の割合で: python3 share.py count_b|count_k (最適値は scripts/miplib2017-v31.solu、最大化は符号をそろえる)"""
import json,os,sys
W=os.environ['W']; S={}
for l in open('/home/user/enomoto_solver/scripts/miplib2017-v31.solu'):
    t=l.split()
    if len(t)==3 and t[0] in('=opt=','=best='): S[t[1]]=float(t[2])
L=[json.loads(l) for l in open(f'{W}/w/{sys.argv[1]}.jsonl')]; T=[];nl=0
for r in L:
    a,b=r.get('lp0'),r.get('lp1'); k=r.get('rows') or r.get('fix') or 0
    if not k: continue
    if a is None or b is None: nl+=1; print('LP なし',r['p'],k); continue
    o=S.get(r['p']); g=None if o is None or abs(o-a)<1e-9 else (b-a)/(o-a); T.append((g if g is not None else -1,r['p'],k,a,b,o,r.get('sec')))
print(sys.argv[1],'数えた',len(L),'誤り',sum('err' in r for r in L),'当たる',sum(bool(r.get('rows') or r.get('fix')) for r in L),'5% 以上',sum(t[0]>=.05 for t in T),'1% 以上',sum(t[0]>=.01 for t in T))
for t in sorted(T,reverse=True):
    if t[0]>=.001 or '-a' in sys.argv: print(f'{t[1]} 数 {t[2]} LP {t[3]:.6g} → {t[4]:.6g} 最適 {t[5]} 割合 {100*t[0]:.1f}% {t[6]} 秒')
