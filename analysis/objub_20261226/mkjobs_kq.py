# bppc8-09・timok の k3 の損の元の切り分け。jobs_kq.json = 既定 / 対照 (種 +10) / x (lp_hide だけ)、版 ab37de08c2、
# 4T・300 秒・直列、選びに使っていない種 4〜9 (種ごとに 3 腕を続けて回し、始める腕をずらす)。kq の側は WIDECOEF の直した版を待って別に測る。jobs_kq1.json = 道筋の比べ (1T、種 1・4)
import json
P=('bppc8-09','neos-4391920-timok'); A=[('def',None),('x','x'),('kq','kq'),('kq3','kq3')]
e=lambda v,t:dict({'ENOMOTO_MIP_OBJUB':v} if v else {},THREADS=t)
B=[('def',None,0),('defb',None,10),('x','x',0)]
J=[[p,s+d,300,f'r{a}_4T',e(v,'4')] for i,s in enumerate(range(4,10)) for p in P for a,v,d in B[i%3:]+B[:i%3]]
J1=[[p,s,90,f'r{a}_1T',e(v,'1')] for p in P for s in (1,4) for a,v in A]
json.dump(J,open('jobs_kq.json','w')); json.dump(J1,open('jobs_kq1.json','w')); print(len(J),len(J1))
