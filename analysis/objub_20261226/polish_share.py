# 根の LP の前の磨き直し (POLISH_ROOT p) が全体の時間に占める割合と、解の値の変わり方を、手元のログで数える (python3 polish_share.py > polish_share.txt)
import glob,gzip,re,collections,os
B=os.path.dirname(os.path.abspath(__file__))+'/../'
G=collections.defaultdict(list); n=pol=nr=0; probs=set()
for f in glob.glob(B+'removeC_20261224/logs/*.log.gz'):
    if re.match(r'.*/h_t?a_',f): continue
    try: s=gzip.open(f,'rt',errors='replace').read()
    except Exception: continue
    b=os.path.basename(f)[:-7]; p=re.sub(r'_s\d+$','',b); m=re.search(r'_\d+[tT]_(.+)$',p); p=m[1] if m else p.split('_',1)[-1]
    th='4T' if re.search(r'_4[tT]_',b) else '1T'
    ts=[float(x) for x in re.findall(r'nodes \d+ \(([\d.]+)s\)',s)[-1:]] or [max([float(x) for x in re.findall(r'\(([\d.]+)s\)',s)] or [0])]
    n+=1; probs.add(p); tot=ts[-1]
    sec=rs=0.; dz=[]; seen=False; k=0; wait=None
    for l in s.splitlines():
        if re.match(r'MIP: restart \d+ \(',l): seen=True
        m=re.match(r'MIP: POLISH_ROOT p: presolved polish of (\S+): (\S+) ?\S* ([\d.]+)s',l)
        if m: sec+=float(m[3]); rs+=float(m[3])*seen; k+=1; wait=float(m[1]); continue
        m=re.match(r'MIP: new incumbent (\S+) at',l)
        if m and wait is not None:
            try: dz.append(float(m[1])-wait)
            except ValueError: pass
            wait=None
    if k: pol+=1; nr+=rs>0; G[p,th].append((sec/max(tot,sec,.01),sec,rs,tot,k,max((abs(d) for d in dz),default=0)))
print(f'ログ {n} 本 ({len(probs)} 問の名)、磨きのあるログ {pol} 本 ({len({k[0] for k in G})} 問)、うち再スタート後の磨きのあるログ {nr} 本')
for c in (.01,.05,.1): print(f'磨きが全体の {c:.0%} 以上のログのある問題 (1 秒以上の磨きに限る):',sorted({k for k,v in G.items() if any(x[0]>=c and x[1]>=1 for x in v)}))
print('| 問題 | スレッド | 本数 | 磨きの割合 中央 / 最大 | 磨き 秒 最大 | うち再スタート後 | 全体 秒 (最大の本) | 回数 最大 | 値の変わり 最大 |\n|---|---|---|---|---|---|---|---|---|')
for k,v in sorted(G.items(),key=lambda a:-max(x[1] for x in a[1]))[:25]:
    w=max(v,key=lambda x:x[1]); r=sorted(x[0] for x in v)
    print(f'| {k[0]} | {k[1]} | {len(v)} | {r[len(r)//2]:.3f} / {r[-1]:.3f} | {w[1]:.2f} | {w[2]:.2f} | {w[3]:.1f} | {max(x[4] for x in v)} | {max(x[5] for x in v):.2e} |')
