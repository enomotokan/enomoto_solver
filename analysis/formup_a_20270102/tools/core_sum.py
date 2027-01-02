"""芯の一般形の表: python3 core_sum.py (core_gen.jsonl と solu から。最大化の問題は符号を反転して比べる)"""
import json,collections
S={}
for l in open('/home/user/enomoto_solver/scripts/miplib2017-v31.solu'):
    t=l.split()
    if len(t)==3 and t[0] in('=opt=','=best='): S[t[1]]=float(t[2])
L=[json.loads(l) for l in open('../core_gen.jsonl')]; H=set(open('../core_hold.txt').read().split()); print('問題',len(L)); C={k:collections.Counter() for k in('g0','g1','g2')}; T={k:[] for k in C}
for r in L:
    o=S.get(r['p']); a=r.get('lp0')
    for k in C:
        d=r.get(k)
        if not d or not('first' in d or 'same' in d): continue
        e=r[d['same']] if 'same' in d else d; c=C[k]; c['解いた']+=1; c['未見']+=r['p'] in H; fs=e['first']
        if o is None or a is None: c['最適値か根の LP なし']+=1; continue
        q=min((o,-o),key=lambda v:(v<a-1e-6*max(1,abs(a)),abs(v-a))); tol=1e-4*max(1,abs(q)); eq=e['bd']>=q-tol; full=e['best'] is not None and e['best']<=q+tol; gap=(e['bd']-a)/(q-a) if q-a>1e-9*max(1,abs(q)) else None
        c['芯が最適まで']+=fs[0]=='Optimal'; c['芯の下界=最適値']+=eq; c['埋め直しで最適値']+=full; c['両方 (証明つきで解けた)']+=eq and full; c['解は出た']+=e['best'] is not None; c['1 度で埋まった']+=e['best'] is not None and e['nf']+e['ng']==0; c['やり直しの後に埋まった']+=e['best'] is not None and e['nf']+e['ng']>0
        if not(eq and full): T[k].append(e['sec'])
        if k=='g0' or 'same' not in d: print(f"{r['p']:24s} {k} {'未' if r['p'] in H else '既'} 外す {d['SI']}/{r['nI']} 芯 {fs[0][:8]} {fs[3]}秒 下界 {e['bd']:.6g} LP {a:.6g} 最適 {q:.6g} 閉じ {None if gap is None else round(100*gap)}% 解 {e['best']} 式 {e['nf']}+{e['ng']} {e['st']} {e['sec']}秒")
for k in C: t=sorted(T[k]); print(k,dict(C[k]),'外れの秒 中央',t[len(t)//2] if t else None,'最大',t[-1] if t else None,'和',round(sum(t)))
