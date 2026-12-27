"""番の中の見積もりの机上: python3 needsim.py 追跡のログ... (ENOMOTO_MIP_DWBOUND_TRACE=1 と 1vhce の stderr)
D = 主問題の値 − その π の下界 (列生成が終われば 0)、G = 打ち切り値 − 全体の下界。D が G より大きい間は、この π の下界が木の下界を越える見込みがない。
直近の半分の手間での log D の減る速さから、D が G に届くまでの手間を見積もり、番の残りより多ければ番を終えるとしたら、どこで終えるかを出す。"""
import math,re,sys
for f in sys.argv[1:]:
    T=[];turn=0;stop=None;beg=0.0;P=[];glb=lim=None;out=[]
    L=open(f,errors='replace').read().splitlines()
    # 番ごとに区切る: 番の行はその番のパスの後に出る
    seg=[];cur=[]
    for l in L:
        if l.startswith('DWPASS'): cur.append(l.split('\t'))
        elif 'DWBOUND turn' in l:
            m=re.search(r'turn (\d+): work (\S+) \(sum (\S+),.*tree work (\S+) weight.*bound (\S+) -> (\S+), own (\S+), limit (\S+), zero (\w+).*credit (\S+),',l); seg.append((cur,m.groups())); cur=[]
    inc=[float(x) for x in re.findall(r'incumbent (-?[\d.]+(?:e[+-]?\d+)?)','\n'.join(L))]
    H=[]
    name=f.split('/')[-1]
    for cur,(n,used,tot,tw,b0,b1,own,lz,zero,cr) in seg[:6]:
        bud=float(cr)+float(used); st=float(tot)-float(used)
        for c in cur:
            w,l,z,zr=float(c[2])/1e9,float(c[3]),float(c[5]),c[7]=='true'
            if zr or not math.isfinite(z): continue
            H.append((w,z-l))
        out.append((n,float(used),bud,st,len(H)))
    import os
    best=float(os.environ.get('U_'+re.sub(r'\W','_',name.split('_t')[0]),'nan'))
    b=float(seg[0][1][4]) if seg else float('nan'); G=best-b
    print('##',name,'G',round(G,4),'番',[(o[0],round(o[1],2),round(o[2],2)) for o in out])
    if not H: print('  見積もりなし'); continue
    bud,st=out[0][2],0.0; row=[]
    for i,(w,D) in enumerate(H):
        h=[x for x in H[:i] if x[0]<=w/2] or H[:1]
        if i==0: continue
        w0,D0=h[-1]
        if D<=G: row.append(f'{w:.2f}:届');continue
        rt=(math.log(D0)-math.log(D))/(w-w0) if D>0 and w>w0 else 0
        e=math.log(D/G)/rt if rt>0 else math.inf
        row.append(f'{w:.2f}:{e:.1f}/{bud-w:.1f}{"×" if e>bud-w else ""}')
    print('  手間:見積もり/番の残り  ',' '.join(row[:45]))
