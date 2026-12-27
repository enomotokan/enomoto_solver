"""伺いの表: python3 ask_tab.py ログの置き場 → 組ごと (未使用 13 問 / 調整に使った 4 問 / P58 の残り 8 問) に、問題ごとの比と幅・解・下界・解けた数・最大メモリと、
列生成の手間の割合 (1T)・役の秒 (4T)・下界を渡した回数を出す。res_e5.jsonl・res_e6.jsonl とログを読む。両方解けた種だけで秒の比を取る。"""
import json,collections,gzip,math,os,re,sys
L=sys.argv[1]; R=collections.defaultdict(dict)
for f in ('res_e5.jsonl','res_e6.jsonl'):
    if os.path.exists(f):
        for l in open(f): d=json.loads(l); R[d['problem'],d['threads'],d['seed']][d['tag']]=d
TUNED={'noswot','neos-911970','brazil3','mcsched'}; P58={json.loads(l)['problem'] for l in open('scan58.jsonl')}
grp=lambda p:'調整に使った 4 問' if p in TUNED else 'P58 の残り' if p in P58 else '使っていない 13 問'
def dw(p,t,s):
    x=gzip.open(f'{L}/e_{p}_s{s}_t{t}.log.gz','rt',errors='replace').read()
    n=len(re.findall(r'DWBOUND: lower bound',x)); det=re.findall(r'DWBOUND start: .*?work (\S+) of root (\S+) \((\S+?)s\)',x)
    if t==1:
        a=sum(float(v) for v in re.findall(r'DWBOUND turn \d+: work (\S+) ',x)); b=sum(float(v) for v in re.findall(r'DWBOUND turn .*?tree work (\S+) ',x)); use=a
        sh=a
    else:
        # 役の秒は、休み (rests) と終わりの行の経過の和
        sh=sum(float(v) for v in re.findall(r'DWBOUND role rests: work \S+ \(sum \S+?, (\S+?)s\)',x))+sum(float(v) for v in re.findall(r'DWBOUND role (?:finished|stopped|infeasible): work \S+ \((\S+?)s\)',x))
    return n,sh,max((float(d[2]) for d in det),default=0)
f=lambda v:'-' if v is None else f'{v:.6g}'
for g in ('使っていない 13 問','調整に使った 4 問','P58 の残り'):
    for t in (1,4):
        print(f'\n## {g}、{t}T'); G=[]; N=[0,0,0]; M=[]
        for p in sorted({k[0] for k in R if grp(k[0])==g}):
            K=[k for k in sorted(R) if k[0]==p and k[1]==t and len(R[k])==2]
            if not K: continue
            q=[]; row=[]
            for k in K:
                a,b=R[k]['def'],R[k]['e']; x,y=a['result'],b['result']; so=(x['status']!='time_limit',y['status']!='time_limit'); N[0]+=1; N[1]+=so[0]; N[2]+=so[1]
                M.append((b['rss_mb']/a['rss_mb'],p,b['rss_mb']-a['rss_mb']))
                n,sh,det=dw(*k)
                if all(so): q.append(y['time']/x['time'])
                c=lambda r,z:f"{r['time']:.1f}秒" if z else f"時間切れ {f(r['objective'])}/{f(r['bound'])}"
                row.append(f"s{k[2]} {c(x,so[0])} → {c(y,so[1])} [DW {sh:.1f}{'手間' if t==1 else '秒'}、渡し {n}、検出 {det:.3f}秒]")
            if q: gm=math.exp(sum(map(math.log,q))/len(q)); G.append(gm); r=f'比 {gm:.2f} ({min(q):.2f}〜{max(q):.2f})'
            else: r='比 -'
            print(f'{p}: {r}; '+'; '.join(row))
        if N[0]: print(f"計: 走 {N[0]} 組、解けた 既定 {N[1]} / e {N[2]}、比の幾何平均 (問題ごとに均す、{len(G)} 問) {math.exp(sum(map(math.log,G))/len(G)):.3f}" if G else f'計: 走 {N[0]} 組、解けた {N[1]}/{N[2]}',f"、最大メモリの比 中央 {sorted(M)[len(M)//2][0]:.3f}、最大 {max(M)[0]:.3f} ({max(M)[1]} {max(M)[2]:+d} MB)")
