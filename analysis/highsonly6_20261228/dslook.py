# DUALSTACK=1 の走のログから、段の手間の秒・固定の本数・空き列・木の手間 w を問題ごとに集め、秒の比と並べる
import gzip,re,json,glob,os,math
from statistics import mean
R={}
for l in open('dspair.jsonl'):
    d=json.loads(l); R[d['p'],d['q'],d['who']]=d
rows=[]
for (p,q,w),d in R.items():
    if w!='on' or (p,q,'off') not in R: continue
    off=R[p,q,'off']; n=0;sec=0;wall=0;fx=0;work=0;free0=0;share=[]
    for l in gzip.open(f'logs_dspair/{p}_q{q}_on.log.gz','rt',errors='replace'):
        if 'MIP: DUALSTACK: LP' not in l: continue
        n+=1; fr=int(re.search(r'columns (\d+)',l)[1]); wk=float(re.search(r'work ([\d.]+)s',l)[1])
        t=sum(float(x) for x in re.findall(r'fixed \d+, ([\d.]+)s',l)); m=re.search(r'newly fixed (\d+) -> (\d+)',l); f=int(m[2])-int(m[1]) if m else 0
        sec+=t; fx+=f; wall+=float(m and re.search(r'-> \d+ \(([\d.]+)s',l)[1] or 0); work=work or wk; free0=free0 or fr
        share.append((round(t,2),f,fr,round(wk,1)))
    r=(d['time']+1)/(off['time']+1)
    rows.append((p,q,n,sec,fx,free0,work,r,off['time'],d['time'],share,wall))
print('問題 並 段数 手間の秒 固定 空き w 比 切 入 | 段ごと (秒, 固定, 空き, w)')
for x in sorted(rows,key=lambda x:-x[3]): print(f'{x[0]:24s} {x[1]} {x[2]:2d} {x[3]:7.2f} {x[4]:6d} {x[5]:6d} {x[6]:7.1f} {x[7]:.3f} {x[8]:.1f} {x[9]:.1f} | 壁 {x[11]:.1f} |',*x[10][:4])
g=lambda s:math.exp(mean(math.log(x[7]) for x in s)) if s else float('nan')
for nm,c in [('固定 20% 以上',lambda x:x[4]>=.2*max(1,x[5])),('固定 1〜20%',lambda x:.01*x[5]<=x[4]<.2*x[5]),('固定 1% 未満',lambda x:x[4]<.01*max(1,x[5]))]:
    s=[x for x in rows if c(x)]; print(nm,len(s),'組 比 %.3f'%g(s))
