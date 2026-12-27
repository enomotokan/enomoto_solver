"""「落としてよい残り」の線の検査: fuzz_line.py 始 終。tailbits の問題の行に、行ごとの倍率 (1e-10〜1e6) と係数の相対のずれ (0〜1e-10) を掛ける。
正解は元の整数の行での総当たり。誤りの種を ERR の行に出す。VUBAGG=0 の走 (別のプロセス) と突き合わせて、VUBAGG だけの誤りを数える (小さい行は切っても許容に埋もれうるため)"""
import os,random,sys
S="/tmp/claude-0/s/879952414304/scratchpad"; sys.path.insert(0,S+"/r36/scripts"); import mip_fuzz_tailbits as T
def pert(sd,fl):
    r=random.Random(sd+77); out=[]; mode=sd%4
    for t,s,b in fl:
        k=r.choice([1,1e-9,1e-10,1e3,1e6]) if mode in(1,3) else 1.0
        d=lambda: 1+(r.choice([0,1e-13,1e-12,1e-11,1e-10,3e-10])*r.choice([-1,1]) if mode>=2 else 0)
        out.append(([(j,a*k*d()) for j,a in t],s,b*k))
    return out
a,b=int(sys.argv[1]),int(sys.argv[2]); e=[0]*4; o=[0]*4; ex=[]
for sd in range(a,b):
    n,c,x,fl=T.make(sd); t=T.truth(n,c,x); f=pert(sd,fl)
    m=T.solve(n,c,f,1)
    if not ((t is None and 'infeas' in m.status) or (t is not None and m.status=='optimal' and abs(m.objective-t)<1e-6)): print("ERR",sd,sd%4,t,m.status,m.objective,flush=True)
