# 直しの直前 (bench5 の .so = 68f1d70a1a) と直した版の 1T: P58 は 1 回ずつ、大きい 5 問は直した版を 2 回
import sys,json,re,math,random,itertools; sys.argv=['x']
W='/tmp/claude-0/s/287748669546/scratchpad/'; M='/home/user/enomoto_solver/'
sys.path[:0]=[M+'analysis/wallclock_20261225',M+'scripts',M+'analysis/cbcimpl_20261029']
import run_clock as rc, run_miplib_benchmark as rb, probs
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
exec(open(W+'df2.py').read().split('def L(')[0].split('import glob')[1])
o=Path(W+'ab4'); o.mkdir(exist_ok=True)
B='rocII-5-11 irish-electricity netdiversion uccase12 supportcase33'.split()
SK=re.compile(r'MEMCAP|^MIP: +\d+\.\d+s nodes|^MIP: ROWDOM|PRELCG summary')
def go(a):
    p,k=a; r={}
    arms=[('old',W+'bench5'),('new',M)]; arms=arms[::-1] if k%2 else arms
    if p in B: arms.append(('new2',M))
    for arm,wt in arms:
        g=rc.run(p,'1',o,Path(wt),Path(W+'clkshim.so'),420,300,rb,dict(_tag=f'_{arm}'))
        L=rc.read(g); j=next((json.loads(l) for l in L if l.startswith('{"status')),{})
        r[arm]=(j.get('status'),round(j.get('time') or 330,2),j.get('nodes'),j.get('objective')); r[arm+'L']=[n(l) for l in L if l.startswith(('MIP','CUT')) and not SK.search(l)]
    d=lambda a,b:next((f'{i}/{len(r[a+"L"])}' for i,(x,y) in enumerate(itertools.zip_longest(r[a+'L'],r[b+'L'])) if x!=y),None)
    return p,r['old'],r['new'],r.get('new2'),d('old','new'),d('new','new2') if p in B else '-'
R=[]
with ThreadPoolExecutor(4) as ex:
    for p,a,b,c,d,e in ex.map(go,[(p,k) for k,p in enumerate(list(probs.PROBS)+B)]):
        l=math.log((b[1]+10)/(a[1]+10)); print(p,a,b,c or '','比',round(math.exp(l),3),'old/new',d,'new/new2',e,flush=True)
        if p not in ('mc11','timtab1','noswot','10teams'): R.append((l,d))
for t,m in (('全体',[l for l,_ in R]),('道筋の変わった',[l for l,d in R if d])):
    b=sorted(sum(random.choices(m,k=len(m)))/len(m) for _ in range(4000)); print(t,len(m),*(round(math.exp(x),3) for x in (sum(m)/len(m),b[100],b[3900])))
