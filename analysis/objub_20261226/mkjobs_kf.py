# lphide_dom の版での切り分け (4T・300 秒・直列): 既定・既定の対照 (種 +10)・x (lp_hide だけ)・k・kco。腕の順は組ごとに回す
import json
kb=[]
for j in json.load(open('jobs_kb.json')):
    if j[0] not in kb: kb.append(j[0])
A=['swath2','fiball','dano3_3','neos-4359986-taipa','opt1217']; O=A+['bienst1','bienst2','swath3']
def grp(p,s,i):
    a=[[p,s,300,'kfdef_4T',{}],[p,s+10,300,'kfdefb_4T',{}]]+[[p,s,300,f'kf{x}_4T',{'ENOMOTO_MIP_OBJUB':x}] for x in('x','k','kco')]
    for j in a: j[4]['THREADS']='4'
    return a[i%5:]+a[:i%5]
g=[(p,s) for s in(1,2,3) for p in A]
json.dump([j for i,(p,s) in enumerate(g) for j in grp(p,s,i)],open('jobs_kf1.json','w'))
r=[p for p in kb if p not in O]; print(len(kb),len(r),r)
json.dump([j for i,p in enumerate(r) for j in grp(p,1,i)],open('jobs_kf2.json','w'))
# 既定の道筋が前の版と同じか (1T) と、dell の状態
json.dump([[p,1,60,'chk1T',{'THREADS':'1'}] for p in('bienst1','opt1217','swath2','fiball','p0201','misc07','gt2','rentacar','mas76')],open('jobs_kfchk.json','w'))
json.dump([['dell',s,60,f'kfdell_{x}_{t}T',{'ENOMOTO_MIP_OBJUB':x,'THREADS':str(t)}] for t,n in((4,8),(1,2)) for s in range(1,n+1) for x in('x','k','kco')],open('jobs_kfdell.json','w'))
