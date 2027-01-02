"""scripts/mip_fuzz_vs_highs.py と同じ乱数の問題を、許容ギャップを残して解き、HiGHS (ギャップ 1e-9) の最適値 z* と比べる:
python3 fuzz_gap.py 問題数 [開始seed]。見るのは (1) 状態が同じ、(2) 解の値が z* から許容ギャップの内、(3) 報告した下界が z* を超えない (LP では下界なし)。
ギャップは問題ごとに 1e-4・1e-3・1e-2 を順に使う"""
import os,sys,time
R=os.path.dirname(os.path.abspath(__file__))+'/../../scripts/mip_fuzz_vs_highs.py'
src=open(R).read().split('N=int(sys.argv[1])')[0]
src=src.replace('mip_rel_gap=1e-9, threads','mip_rel_gap=GAP, threads').replace('return s.status, s.objective,','return s.status, s.objective, s.best_bound,')
assert 'GAP' in src and 'best_bound' in src
__file__=R; exec(src)
N=int(sys.argv[1]); start=int(sys.argv[2]) if len(sys.argv)>2 else 0; bad=0; gaps=0; t0=time.time()
for seed in range(start,start+N):
    GAP=(1e-4,1e-3,1e-2)[seed%3]; lp=gen(seed); hs,ho=highs(lp); os_,oo,bd,x=ours(lp)
    hm={'Optimal':'optimal','Infeasible':'infeasible','Unbounded':'unbounded'}.get(hs,hs); ok=hm==os_
    if ok and hm=='optimal':
        e=1e-6*(1+abs(ho)); ok=ho-e<=oo<=ho+GAP*max(abs(oo),abs(ho))+e and (bd is None or bd<=ho+e); gaps+=oo>ho+e
    if not ok:
        bad+=1
        if bad<=10: print('seed',seed,'gap',GAP,'highs',hs,ho,'ours',os_,oo,bd)
print('bad',bad,'of',N,'ギャップの内で終わった',gaps,'time %.1f'%(time.time()-t0))
