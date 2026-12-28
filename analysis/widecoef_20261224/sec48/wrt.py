import sys
Q='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0],Q,'exec'),g)
for s in map(int,sys.argv[2:]):
    (lo,up,c,it,rows,rl,ru),_=g['gen'](s,True); L=[f'{len(c)} {len(rows)}']
    L+=[f'{lo[j]} {up[j]} {c[j]}'+(' i' if it[j] else '') for j in range(len(c))]
    L+=[f'{l} {u} {len(r)} '+' '.join(f'{j} {a}' for j,a in r) for r,l,u in zip(rows,rl,ru)]
    open(f'{sys.argv[1]}/smallcoef_mip_{s}.txt','w').write('\n'.join(L)+'\n')
