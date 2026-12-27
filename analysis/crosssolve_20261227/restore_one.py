"""static を書き戻してから 2 問目を解く。rest.py so 前の種 本命の種 選び(all|list|正規表現|-正規表現)"""
import sys,os,ctypes,subprocess,re
sys.path.insert(0,'/home/user/enomoto_solver/scripts')
so,pre,tgt,sel=sys.argv[1:5]
import lp_fuzz_wide as W, enomoto_solver
base=next(int(l.split('-')[0],16) for l in open('/proc/self/maps') if '_core.abi3.so' in l)
S=[]
for l in subprocess.run(['nm','-S','-C',so],capture_output=True,text=True).stdout.splitlines():
    m=re.match(r'([0-9a-f]+) ([0-9a-f]+) [bdBD] (.*)',l)
    if m and '_core::' in m[3] and '__RUST_STD_INTERNAL' not in m[3]: S.append((int(m[1],16),int(m[2],16),m[3]))
# TLS は別なので番地が .data/.bss の範囲のものだけ
lo=int(os.environ.get('LO','1909b40'),16); hi=int(os.environ.get('HI','1936464'),16)
S=[s for s in S if lo<=s[0]<hi]
snap={s:ctypes.string_at(base+s[0],s[1]) for s in S}
for a in pre.split(','):
    if a: W.ours(W.gen(int(a),True))
ch=[s for s in S if ctypes.string_at(base+s[0],s[1])!=snap[s]]
if sel=='list':
    for s in sorted(ch,key=lambda s:s[2]): print('CH',s[1],s[2],file=sys.stderr)
    sys.exit()
n=0
CAND=[s for s in ch if 'solver::' in s[2] and s[2].endswith('::V')]
if sel=='names': print(len(CAND),file=sys.stderr); sys.exit()
if sel[0]=='#':
    a,b=map(int,sel[1:].split(':')); IDX=set(map(S.index,CAND[a:b]))
    if b-a==1: print('NAME',sel,CAND[a],file=sys.stderr)
for s in ch:
    hit=(bool(re.search(r"solver::",s[2])) and s[2].endswith("::V") and S.index(s) in IDX) if sel[0]=="#" else sel=="all"
    if hit: ctypes.memmove(base+s[0],snap[s],s[1]); n+=1
W.ours.__globals__  # noqa
r=W.ours(W.gen(int(tgt),True)); print('RES',sel,n,r[0],r[1],file=sys.stderr)
