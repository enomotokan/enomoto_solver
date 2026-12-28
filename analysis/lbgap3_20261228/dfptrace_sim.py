# 当たりの位置のトレースから、続け方の規則ごとに 見つかる対・使う手間 を見積もる
import re,glob,gzip,os,sys,math
tr=os.path.join(os.path.dirname(os.path.abspath(__file__)),'dfptrace')
L=os.path.join(os.path.dirname(os.path.abspath(__file__)),'../removeC_20261224/logs')
WT=5.55
def info(p):
    f=f'{L}/dfpcnt3_1T_{p}_s1.log.gz'
    if not os.path.exists(f): return None
    for l in gzip.open(f,'rt',errors='replace'):
        m=re.search(r'DFPROBE: probed.*other presolve gain ([\d.e+-]+) in ([\d.e+-]+) ticks',l)
        if m: return float(m.group(1)),float(m.group(2))
    return None
rows=[]
for f in sorted(glob.glob(tr+'/*.txt.gz')):
    p=os.path.basename(f)[:-7]
    hits=[];tot=None;secs=None
    for l in gzip.open(f,'rt'):
        m=re.search(r'T: pair (\d+) at probe (\d+) work (\d+)',l)
        if m: hits.append(int(m.group(3)));continue
        m=re.search(r'DFPROBE: probed (\d+).*\(work ([\d.e+]+) of [\d.e+]+, ([\d.]+)s\)',l)
        if m and tot is None: tot=float(m.group(2));secs=float(m.group(3))
    o=info(p)
    if tot is None or o is None: continue
    rows.append((p,hits,tot,secs,o))
def rule(name,fn):
    P=W=S=0;lines=[]
    for p,h,tot,secs,(g,t) in rows:
        other=t/WT
        w=fn(h,tot,other,g/t if t>0 else 0)
        w=min(w,tot)
        k=sum(1 for x in h if x<=w)
        s=secs*w/tot if tot>0 else 0
        P+=k;S+=s;lines.append((p,k,len(h),s))
    print(f'{name}: 対 {P}、秒 {S:.1f}、0 対問題の秒 {sum(s for _,k,_,s in lines if k==0):.1f}')
    return lines
def doubling(start_frac):
    def fn(h,tot,other,e):
        w0=start_frac*other; start=0; ln=w0
        while True:
            end=start+ln
            if end>=tot: return tot
            g=sum(1 for x in h if start<x<=end)
            if g==0: return end
            start=end; ln*=2
    return fn
def since_last(w0f):
    # 最後の当たりまでの手間と同じだけ当たりなしで続ける (最初は w0)
    def fn(h,tot,other,e):
        w0=w0f*other; last=0
        for x in h:
            if x-last>max(last,w0): return last+max(last,w0)
            last=x
        return min(tot,last+max(last,w0))
    return fn
res={}
res['cur']=rule('今 (最初の窓 = 1/2、その後は効率)', lambda h,tot,o,e: 0.5*o)
for fr in [0.5,0.25,0.125,1/16,1/32]:
    res[f'd{fr}']=rule(f'倍の窓 (最初 {fr})、窓に対があれば続ける', doubling(fr))
for fr in [0.5,0.125,1/32]:
    res[f's{fr}']=rule(f'最後の当たりから同じだけ (最初 {fr})', since_last(fr))
if len(sys.argv)>1:
    for i,(p,k,n,s) in enumerate(res['cur']):
        print(p, n, ' '.join(f'{res[key][i][1]}/{res[key][i][3]:.1f}' for key in res))
print('--- 上限つき')
def capped(fr,cap):
    d=doubling(fr)
    return lambda h,tot,o,e: min(d(h,tot,o,e),cap*o)
for fr in [0.125,1/16]:
    for cap in [0.5,1.0,2.0]:
        rule(f'倍の窓 (最初 {fr})、上限 {cap} × ほかの手間',capped(fr,cap))
