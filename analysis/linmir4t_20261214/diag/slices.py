import re,sys,statistics as st
pat=re.compile(r"LCGTK2: thr (\S+) wall ([0-9.e-]+) ticks ([0-9.e+-]+) extra (\d) conflicts (\d+) .* lx \[([0-9, ]*)\]")
for f in sys.argv[1:]:
    S=[]; other=0
    for l in open(f):
        m=pat.search(l)
        if not m: continue
        if m.group(1)!='lcg': other+=1; continue
        w,t,c=float(m.group(2)),float(m.group(3)),int(m.group(5)); lx=list(map(int,m.group(6).split(',')))
        S.append((w,t,c,9.252*lx[12]))
    n=len(S); W=sum(x[0] for x in S); T=sum(x[1] for x in S); C=sum(x[2] for x in S); L=sum(x[3] for x in S)
    print(f.split('/')[-1], '切れ',n,'他',other,'壁 %.2fs 手間 %.2e 手間/壁 %.2e 衝突 %d lin の割合 %.3f'%(W,T,T/max(W,1e-9),C,L/max(T,1)))
    q=max(1,n//5)
    for i in range(0,n,q):
        g=S[i:i+q]
        print('   切れ %3d-%3d: 壁の中央 %.4f 手間の中央 %.2e 手間/壁 %.2e lin %.3f 衝突/切れ %.0f'%(i,i+len(g)-1,st.median(x[0] for x in g),st.median(x[1] for x in g),sum(x[1] for x in g)/max(sum(x[0] for x in g),1e-9),sum(x[3] for x in g)/max(sum(x[1] for x in g),1),sum(x[2] for x in g)/len(g)))
