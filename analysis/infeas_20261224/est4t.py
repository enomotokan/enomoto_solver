"""hb を 4T に広げたときの得と損の見積もり (既にあるログだけから): 根の並列の解探しの秒を、証明の側の秒までに切ったと仮定する。
証明の側の秒 = 木の始め (なければ終わり) − 解探しの秒。道筋が変わることは数えない (得は上限の目安)。python3 est4t.py"""
import gzip,glob,re,json,math,random
random.seed(1); H3=('robust FJ','feasibility pump','local search')
def read(g):
    s=gzip.open(g,'rt',errors='replace').read(); m=re.search(r'TRSTAT: tree start outer ([\d.]+)',s)
    hs=[(n,r,float(x)) for n,r,x in re.findall(r'MIP: root heuristic (.*?): (.*?)\(([\d.]+)s\)',s) if n in H3]
    e=re.findall(r'early FJ/Local-MIP for the feas.*?found (true|false).*?\(([\d.]+)s, cap',s)
    return s,float(m[1]) if m else None,hs,e
T={}
for l in open('res_inf_t4_GU3W.jsonl'):
    r=json.loads(l); T[r['tag'].split('_')[-1],r['problem']]=r['result']
ps=sorted(p for a,p in T if a=='def'); L=[];a0=a1=0
for p in ps:
    x=T['def',p]; t=min(x.get('time') or 120,120) if x['status']!='crash' else 120; n=t
    if x['status']=='infeasible':
        s,ts,hs,e=read(glob.glob(f'logs_ab/inf_def_{p}_s1_t4_ours*')[0]); h=sum(v for _,_,v in hs)
        if not hs: h=sum(float(v) for _,v in e)   # 前処理の早めの FJ だけの問題 (fhnw-binpack4)
        proof=max((ts or t)-h,0.0); n=t-max(0,h-proof); a0+=t;a1+=n
        if t-n>0.5: print(f'{p:26s} {t:6.1f} -> {n:6.1f}  解探し {h:5.1f}  証明の側 {proof:5.1f}')
    L.append(math.log((n+10)/(t+10)))
b=sorted(sum(random.choices(L,k=len(L)))/len(L) for _ in range(9999))
print(f'実行不能 26 問の和 {a0:.0f} -> {a1:.0f} 秒、46 問の比 (秒+10) {math.exp(sum(L)/len(L)):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9750]):.3f}]')
print('P58 4T: 3 つの解探しが、まだ解のない間に最初の解を出した回と、その秒')
c=0
for g in sorted(glob.glob('logs_ab/p58_def_*_t4_ours*')):
    s,ts,hs,e=read(g); q=g.split('p58_def_')[1].split('_t4')[0]
    fs=re.search(r'"first_solution_time": ([\d.]+)',s)
    # 解のない間に回った解探し: 最初の暫定解の行より前
    k=s.find('new incumbent'); pre=[(n,r[:40],v) for n,r,v in ((n,r,float(x)) for n,r,x in re.findall(r'MIP: root heuristic (.*?): (.*?)\(([\d.]+)s\)',s[:k if k>0 else None])) if n in H3]
    if pre or [1 for f,_ in e]: c+=1; print(' ',q,'解探し(解なし)',pre,'早め',e,'最初の解',fs and fs[1],'木',ts)
print(c)
