"""道筋を変えた時計の読みの行を二分で探す: python3 find_site.py <作業木 (行番地つき)> <shim.so> <置き場> <問題> <scale> [--wall 90]
1 回目に CLKF_REC で読みの番地を集め、addr2line で src の行にまとめる。その行の集まりだけ時計を scale 倍にして解き、最初の違いの行番号が
全体を変えたときと同じ所に出る最小の集まり (1 行ずつ) を探す。結果は標準出力 1 行ずつ。
--same: 普段の速さどうしでも揺れる問題用。その行だけ時計を scale 倍 (0.001 = ほぼ止める) にすると、全体を変えたときと同じになる最小の集まりを探す (半分ずつ 2 本並べて解く)。"""
import argparse,re,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent; MAIN=D.parents[1]
a=argparse.ArgumentParser(); [a.add_argument(x) for x in ('wt','shim','out','p','scale')]; a.add_argument('--wall',type=float,default=90); a.add_argument('--tl',type=float,default=300); a.add_argument('--same',action='store_true'); A=a.parse_args(); av=sys.argv; sys.argv=['x']
sys.path[:0]=[str(D),str(Path(A.wt)/'scripts')]
import run_clock as rc, run_miplib_benchmark as rb
from recmp_lib import lines,first,SK
wt=Path(A.wt).resolve(); out=Path(A.out).resolve(); out.mkdir(parents=True,exist_ok=True); shim=Path(A.shim).resolve()
so=next((wt/'python/enomoto_solver').glob('_core*.so'))
NL=[None]
def go(tag,sc,**ex): return lines(rc.run(A.p,sc,out,wt,shim,A.wall,A.tl,rb,dict(_tag=tag,_lines=NL[0],**ex)))
rec=out/f'{A.p}_{A.scale}.rec'
base=go('_b','1'); full=go('_rec',A.scale,CLKF_REC=str(rec))
i0=first(base,full)
if i0 is None: print(A.p,A.scale,'同じ'); sys.exit()
rl=rc.read(out/f'{A.p}_1_b.log.gz'); c=0
for k,l in enumerate(rl):
    if l.strip() and not SK.search(l): c+=1
    if c>i0+1: break
NL[0]=k+3
print('##',A.p,A.scale,'最初の違い',i0,'\n   ',base[i0][:200],'\n   ',full[i0][:200],flush=True)
R=[l.split() for l in open(rec)]; ad=sorted({x for r in R for x in r[1:] if x!='0'})
res=subprocess.run(['addr2line','-i','-a','-e',str(so)],input='\n'.join(hex(int(x,16)-1) for x in ad),capture_output=True,text=True).stdout
loc={};k=-1
for l in res.split('\n'):
    if l.startswith('0x'): k+=1; loc[ad[k]]=[]
    elif l: loc[ad[k]].append(l.split(' ')[0])
SRC=re.compile(r'/(src/(?!ticks|phase_timing|cancel).*)$')
site={} # src の行 -> 番地 (内側から最初の src の行)
for r in R:
    for x in r[1:]:
        m=next((SRC.search(u) for u in loc.get(x,[]) if SRC.search(u) and '/rustc/' not in u and '.cargo' not in u),None)
        if m: site.setdefault(m[1],set()).add(x); break
L=sorted(site); print('   読みの行',len(L),flush=True)
def test(S,i,_n=[0]):
    _n[0]+=1; f=out/f'{A.p}_{A.scale}_s{_n[0]}.txt'; f.write_text('\n'.join(x for s in S for x in site[s]))
    v=go(f'_s{_n[0]}',A.scale,CLKF_SITES=str(f)); j=first(base[:i+1],v[:i+1]); return j is not None
if A.same: # full と同じになるか (違いの所まで進んでいること)
    def test(S,i,_n=[0]):
        _n[0]+=1; k=_n[0]; f=out/f'{A.p}_{A.scale}_s{k}.txt'; f.write_text('\n'.join(x for s in S for x in site[s]))
        v=go(f'_s{k}',A.scale,CLKF_SITES=str(f)); r=len(v)>i and first(full[:i+1],v[:i+1]) is None; print('   試し',k,len(S),r,S[:3] if len(S)<4 else '',flush=True); return r
def find(S,i):
    while len(S)>1:
        h=S[:len(S)//2]
        if A.same:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(2) as ex: a,b=ex.map(lambda q:test(q,i),(h,S[len(S)//2:]))
            if a==b: print('   両方',a); return S
            S=h if a else S[len(S)//2:]; continue
        if test(h,i): S=h
        elif test(S[len(S)//2:],i): S=S[len(S)//2:]
        else: return S # 組で初めて起きる
    return S
print('   原因:',find(L,i0)[:12],flush=True)
