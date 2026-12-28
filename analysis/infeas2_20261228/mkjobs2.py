# 1 つずつ外して効く所を見る (1T、種 1〜3 と q1・q2): hb = 解探しを証明の手間までに (HEURBAL=1、4T は fh4、既存の試作)、
# cut = 根のカットを下界が動かなくても 60 巡まで (CUTFLAT=0・CUT_STALL=60)、hbcut = 両方
import json
C={'ENOMOTO_MIP_CUTFLAT':'0','ENOMOTO_T_MIP_CUT_STALL':'60'}; J=[]
for p in ('neos859080','stein45inf'):
    for n,s in ((p,1),(p,2),(p,3),(p+'_q1',1),(p+'_q2',1)):
        for t in (1,4):
            H={'ENOMOTO_MIP_HEURBAL':'1' if t==1 else 'fh4'}
            for a,e in (('hb',H),)+((('cut',C),('hbcut',{**H,**C})) if p=='neos859080' else ()): J.append([n,s,60,f'inf2{a}_{t}T',dict(e,THREADS=str(t))])
json.dump(J,open('jobs2.json','w')); print(len(J))
