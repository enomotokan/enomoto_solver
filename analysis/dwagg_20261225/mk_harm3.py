"""種 2・3 の仕事の表 (HEAD5 の挙げた 7 問を先に、解の悪かった 2 問を後に)。順は問題・種ごとに入れ替える。"""
import json
A=['mcsched','neos-3627168-kasai','neos-3402294-bobin','nexp-150-20-8-5','nursesched-medium-hint03','graphdraw-domain','dws008-01']
B=['milo-v12-6-r2-40-1','50v-10']
J=[]
# bobin は種 1 が同じ道筋で 1.24 倍。同じ種を、試作を先にしてもう一度 (札を分ける)
for k,v in (('hc_b','1vhc'),('def_b','0')): J.append(['neos-3402294-bobin',1,300,4,k,{'ENOMOTO_MIP_DWBOUND':v}])
def add(P,t):
    for s in (2,3):
        for i,p in enumerate(P):
            o=[('def','0'),('hc','1vhc')]
            if (s+i)%2: o.reverse()
            J.extend([p,s,300,t,k,{'ENOMOTO_MIP_DWBOUND':v}] for k,v in o)
add(A,4); add(['nexp-150-20-8-5'],1); add(B,4)
json.dump(J,open('jobs_harm3.json','w'),indent=0); print(len(J))
