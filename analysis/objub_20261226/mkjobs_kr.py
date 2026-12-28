# kql3h の残りの問題 (HEAD5 の依頼 2026-12-28): 既定 / kql3h、300 秒・直列・交互、種 1。版は timok・得の側と同じ build (4bf6d70420 + cancel_fix.patch)
# 1T (jobs_kr1.json): WIDECOEF・GGo5 が 1T で測らない 10 問。4T (jobs_kr4.json): 働くと分かっている問題・上乗せの大きそうな問題・その 10 問
import json
N='neos-'
U=['physiciansched5-3','physiciansched6-1','physiciansched6-2','pk1','prod1','prod2','rout','triptim1','triptim7',N+'3116779-oban']
# 1T で 3 の解が良くなった問題 (GGo5 の 14 問から、4T で済んだ timok と得の側の taipa を除く 12 問) と、WIDECOEF の 7 問から 3 問
G=['bppc4-08','fiball','roll3000','swath1','b-ball','bppc8-09',N+'4322846-ryton',N+'5178119-nalagi','swath2',N+'5193246-nerang','ns2071214','opt1217','misc07','nsrand-ipx',N+'3610040-iskar']
# 働かないと分かっていて、前処理か解探しが長い問題 (上乗せの確かめ)
H=['physiciansched3-3','physiciansched3-4','blp-ic98']
V=[('def',{}),('kql3h',{'ENOMOTO_MIP_OBJUB':'kql3h'})]
def J(ps,th): return [[p,1,300,f'r{a}_{th}T',dict(e,THREADS=str(th))] for i,p in enumerate(ps) for a,e in (V if i%2==0 else V[::-1])]
a,b=J(U,1),J(G+H+U,4)
json.dump(a,open('jobs_kr1.json','w')); json.dump(b,open('jobs_kr4.json','w')); print(len(a),len(b))
