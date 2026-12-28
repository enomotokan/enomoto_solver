# CORE2=14eh の P58 4T の害の確かめ。種 1、300 秒、直列・交互 (問題ごとに先後を入れ替え)。
# 並び ×1 (REORDER 既定)・q1・q2 (permute_mps.py の種 1・2、両腕とも REORDER=0)。2 時間の上限に合わせて組を分ける
import json
PERM='/tmp/claude-0/s/756211973318/scratchpad/perm58'
P=[l.split()[0] for l in open('../rowsymh_20261210/p58.txt') if l.strip() and not l.startswith('#')]; assert len(P)==58
for q in ('x1','q1','q2'):
    J=[]
    for i,p in enumerate(P):
        src=p if q=='x1' else f'{PERM}/{p}__{q}.mps'
        e0={'THREADS':4} if q=='x1' else {'THREADS':4,'ENOMOTO_MIP_REORDER':'0'}
        V=[(f'def_{q}',e0),(f'c14eh_{q}',{**e0,'ENOMOTO_MIP_CORE2':'14eh'})]
        J+=[[src,'ours',1,300,a,e] for a,e in V[::1-2*(i%2)]]
    for c in range(3): json.dump(J[c*40:(c+1)*40],open(f'jobs_{q}_{c}.json','w')); print(q,c,len(J[c*40:(c+1)*40]))
