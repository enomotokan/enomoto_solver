# LCGSEGFRUIT の損得。4T 直列。既定 (0)・F=SEGFRUIT・L=LATE・B=両方。引数 off: 1T で切の道筋を pkgA と比べる。small: noswot・timtab1・neos5 (900 秒まで)、waihi: kql3h 種 1〜3 (900 秒)
import subprocess,os,json,glob,re,sys
S='/tmp/claude-0/s/791432708103/scratchpad'; R='/home/user/enomoto_solver'; out=S+'/w34/res.jsonl'
done={d['tag'] for d in map(json.loads,open(out))} if os.path.exists(out) else set()
A={'0':{},'F':{'ENOMOTO_MIP_LCGSEGFRUIT':'1'},'L':{'ENOMOTO_T_MIP_LCGTCLK_LATE':'1'},'B':{'ENOMOTO_MIP_LCGSEGFRUIT':'1','ENOMOTO_T_MIP_LCGTCLK_LATE':'1'}}
def go(tag,f,th,pk='pkgB',lim='900',**x):
    if tag in done: return
    if os.path.exists(S+'/w34/stop'): sys.exit()
    e={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=S+'/'+pk,OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS=str(th),ENOMOTO_MIP_LOG='1',**x)
    L=f'{S}/w34/l/{tag}.log'
    with open(L,'w') as o: p=subprocess.Popen(['python3',R+'/analysis/sumfold_20261225/bounds.py','--one',f,lim,'0'],env=e,stdout=o,stderr=o); _,_,ru=os.wait4(p.pid,0)
    t=open(L,errors='replace').read(); m=re.findall(r'^\{"sense.*$',t,re.M)
    open(out,'a').write(json.dumps(dict(tag=tag,r=json.loads(m[-1]) if m else None,mb=ru.ru_maxrss//1024,stops=t.count('LCGSEGFRUIT stop')))+'\n')
P=lambda n: sorted(glob.glob(f'{R}/.miplib_cache/{n}.mps*'))[0]
W=S+'/hn/neos-4532248-waihi.mps'
for m in sys.argv[1:]:
    if m=='off':
        for n in ('qiu','neos17','dcmulti','h80x6320d','roll3000'):
            for pk in ('pkgA','pkgB'): go(f'off_{n}_{pk}',P(n),1,pk,'300',ENOMOTO_T_MIP_SEED='1')
    if m=='small':
        for s in '123':
            for n in ('noswot','timtab1','neos5'):
                for a in '0FLB'[int(s)-1:]+'0FLB'[:int(s)-1]: go(f'{n}_{s}{a}',P(n),4,ENOMOTO_T_MIP_SEED=s,ENOMOTO_MIP_LCGMEM='1',**A[a])
    if m=='waihi':
        for s in '123':
            for a in '0FLB'[int(s)-1:]+'0FLB'[:int(s)-1]: go(f'waihi_{s}{a}',W,4,ENOMOTO_T_MIP_SEED=s,ENOMOTO_MIP_LCGMEM='1',ENOMOTO_MIP_OBJUB='kql3h',**A[a])
