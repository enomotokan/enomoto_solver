import json,collections
S='/home/user/enomoto_solver/analysis/widecoef_20261224/exact032/'; R='/home/user/enomoto_solver/analysis/infeas_20261224/release032/raw/'
Z={r['種']:r for r in map(json.loads,open(S+'cls.jsonl'))}
Z={k:{a:v[1] for a,v in r.items() if isinstance(v,list)}|{'HiGHS':r['HiGHS']} for k,r in Z.items()}
def cl(k,st,v):
    z=Z[k]; z0=z['0']; lo=z['1e-6相対']
    if st in('not_solved','time_limit'): return '結論なし'
    if st=='infeasible': return '本当の誤り(実行不能)' if z0 is not None else '許容の内(実行不能)'
    t=1e-6*(1+abs(v)); ref=z0 if z0 is not None else z['半ulp'] if z['半ulp'] is not None else z['1e-9'] if z['1e-9'] is not None else z['1e-6']
    if ref is None: ref=lo
    if v>ref+t: return '本当の誤り(値)'
    if v<lo-t: return '本当の誤り(値が良すぎる)'
    return '厳密に正しい' if z0 is not None and abs(v-z0)<=t else '許容の内(値)'
if __name__=='__main__':
    D={}
    for f in ('m31_1','m31_4','v32b_1','v32b_4','vD_1','vD_4','tip_1','tip_4'):
        c=collections.defaultdict(list)
        for l in open(R+f+'.txt'):
            w=l.split()
            if w and w[0] in('BAD','UNSOLVED'):
                k=int(w[1]); v=None if w[3]=='None' else float(w[3]); c[cl(k,w[2],v)].append((k,w[2] if w[2]!='optimal' else v)); D.setdefault(k,{})[f]=cl(k,w[2],v)
        print('==',f,{a:len(b) for a,b in sorted(c.items())})
        for a,b in sorted(c.items()):
            if '実行不能)' not in a or a.startswith('許容'): print('  ',a,b)
    print()
    for k in sorted(Z): print(k,{a:(None if v is None else float('%.9g'%v)) for a,v in Z[k].items()})
