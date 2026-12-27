import glob,re,sys
S='/tmp/claude-0/s/690987479085/scratchpad/bf/cs/'; tot=[0,0,0]; n=0
def rd(f): return {int(l.split()[1]):l.split(None,2)[2].strip() for l in open(f,errors='replace') if l.startswith('RES')}
for f in sorted(glob.glob(S+'*_0.txt')):
    b=f[:-6]; 
    try: D=[rd(b+f'_{k}.txt') for k in (0,1,2)]
    except FileNotFoundError: continue
    ks=set(D[0])&set(D[1])&set(D[2]); n+=len(ks)
    for s in sorted(ks):
        v=[eval(D[k][s],{'nan':float('nan'),'None':None}) for k in (0,1,2)]
        for k in (1,2): tot[k]+=v[k]!=v[0]
        z=v[0][1]
        if any(x[0]!=v[0][0] or (x[1] is None)!=(z is None) or (z is not None and abs(x[1]-z)>1e-7*max(1,abs(z))) for x in v[1:]): print(s,v)
print('種',n,'結果の文字が違う数 =1:',tot[1],'=2:',tot[2])
