# 直した版 (02e4c73de4 以降: 境界を入れたときだけ lp_hide) での 既定 / kq3 / kq3h。bppc8-09・timok、4T・300 秒・直列、
# mkjobs_kq.py と同じ種 4〜9 (種ごとに 3 腕を続けて回し、始める腕をずらす)。kq3h は、かけ直さなければ 3 の解も捨てる控え
import json
P=('bppc8-09','neos-4391920-timok'); A=[('def',None),('kq3','kq3'),('kq3h','kq3h')]
J=[[p,s,300,f'h{a}_4T',dict({'ENOMOTO_MIP_OBJUB':v} if v else {},THREADS='4')] for i,s in enumerate(range(4,10)) for p in P for a,v in A[i%3:]+A[:i%3]]
json.dump(J,open('jobs_kh.json','w')); print(len(J))
