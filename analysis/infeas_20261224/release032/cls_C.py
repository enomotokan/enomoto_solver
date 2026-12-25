import sys,collections; sys.path.insert(0,'/home/user/enomoto_solver/analysis/widecoef_20261224/exact032'); import clsum as C
R=C.R; D={}
for f in ('m31_1','C_sc_1','m31_4','v32b_4','C_sc_4'):
    d={}
    for l in open(R+f+'.txt',errors='replace'):
        w=l.split()
        if w and w[0] in('BAD','UNSOLVED'):
            k=int(w[1]); v=None if w[3]=='None' else float(w[3]); d[k]=(C.cl(k,w[2],v) if k in C.Z else '未分類',w[2] if v is None else v)
    D[f]=d; c=collections.Counter(v[0] for v in d.values()); print(f,len(d),dict(c)); print('   本当の誤り',sorted((k,v[1]) for k,v in d.items() if '本当' in v[0]),'結論なし',[k for k,v in d.items() if v[0]=='結論なし'],'未分類',[k for k,v in d.items() if v[0]=='未分類'])
for t in '14':
    a,b=D['m31_'+t],D['C_sc_'+t]; print(t+'T C で増えた',{k:b[k] for k in b if k not in a},'消えた',{k:a[k] for k in a if k not in b},'変わった',{k:(a[k],b[k]) for k in a if k in b and a[k][0]!=b[k][0]})
