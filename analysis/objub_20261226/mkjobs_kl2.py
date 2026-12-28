# 止められた単体法を破綻と数えない直し (analysis/contlperr_20261227/cancel_fix.patch) を当てた版での timok 4T: 既定 / kq3 / kql3h、
# 種 10〜13 (種 6・8 で kq3 が遅かったので足し)、300 秒・直列 (種ごとに 3 腕を続けて回し、始める腕をずらす)
import json
A=[('def',None),('kq3','kq3'),('kql3h','kql3h')]
J=[['neos-4391920-timok',s,300,f'l{a}_4T',dict({'ENOMOTO_MIP_OBJUB':v} if v else {},THREADS='4')] for i,s in enumerate(range(10,14)) for a,v in A[i%3:]+A[:i%3]]
json.dump(J,open('jobs_kl2.json','w')); print(len(J))
