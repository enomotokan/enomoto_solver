"""既定の求解で実際に読まれる時計の行を集める: python3 reach.py <作業木 (行番地つき)> <shim.so> <置き場> --probs P58|a,b [--th 1] [--wall 60] [--jobs 4]
出力: <置き場>/reach_<th>T.tsv (src の行 \t 読んだ問題の数 \t 読みの合計 \t 呼び出しの道の例)"""
import argparse,json,re,subprocess,sys,collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D=Path(__file__).resolve().parent; MAIN=D.parents[1]
a=argparse.ArgumentParser(); [a.add_argument(x) for x in ('wt','shim','out')]; a.add_argument('--probs',default='P58'); a.add_argument('--th',default='1'); a.add_argument('--wall',type=float,default=60); a.add_argument('--jobs',type=int,default=4); A=a.parse_args(); sys.argv=['x']
sys.path[:0]=[str(D),str(Path(A.wt)/'scripts'),str(MAIN/'analysis/cbcimpl_20261029')]
import run_clock as rc, run_miplib_benchmark as rb, probs
wt=Path(A.wt).resolve(); out=Path(A.out).resolve(); out.mkdir(parents=True,exist_ok=True); shim=Path(A.shim).resolve()
P=list(probs.PROBS) if A.probs=='P58' else A.probs.split(',')
def go(p):
    r=out/f'{p}_{A.th}T.rec'
    # 記録は終わりに書くので、時間切れで止めずに求解の期限で終える
    if not r.exists(): rc.run(p,'1',out,wt,shim,A.wall*3,A.wall,rb,dict(_tag=f'_{A.th}T',CLKF_REC=str(r)),th=A.th)
    return p,r
with ThreadPoolExecutor(A.jobs) as ex: R=[(p,r) for p,r in ex.map(go,P) if r.exists()]
so=next((wt/'python/enomoto_solver').glob('_core*.so')); ad=sorted({x for _,r in R for l in open(r) for x in l.split()[1:] if x!='0'})
o=subprocess.run(['addr2line','-i','-a','-e',str(so)],input='\n'.join(hex(int(x,16)-1) for x in ad),capture_output=True,text=True).stdout
loc={};k=-1
for l in o.split('\n'):
    if l.startswith('0x'): k+=1; loc[ad[k]]=[]
    elif l:
        u=l.split(' ')[0]; m=re.search(r'/(src/.*)$',u)
        if m and '/rustc/' not in u and '.cargo' not in u and not re.search(r'src/(ticks|phase_timing|cancel)\.rs',m[1]): loc[ad[k]].append(m[1])
C=collections.defaultdict(lambda:[set(),0,''])
for p,r in R:
    for l in open(r):
        n,*f=l.split(); s=[y for x in f if x!='0' for y in loc[x]]
        if s: c=C[s[0]]; c[0].add(p); c[1]+=int(n); c[2]=c[2] or ' < '.join(s[1:4])
g=lambda s:(s.rsplit(':',1)[0],int(re.sub(r'\D','0',s.rsplit(':',1)[1]) or 0))
(out/f'reach_{A.th}T.tsv').write_text(''.join(f'{s}\t{len(c[0])}\t{c[1]}\t{c[2]}\n' for s,c in sorted(C.items(),key=lambda t:g(t[0]))))
print(len(R),'問',len(C),'行')
