# 4T の種 1 で (秒+10) の比が 1.1 を越えた問題と 0.9 を下回った問題を、使っていない種 2〜6 で測る (揺れか本物かの確かめ。種 1 は判定に入れない)
import json
E={'THREADS':'4','ENOMOTO_T_MIP_LCGTCLK_LATE':'1'}
V=[('jdef_4T',E),('jkql3h_4T',{**E,'ENOMOTO_MIP_OBJUB':'kql3h'})]
P=['physiciansched6-2','swath2','pk1','rout','opt1217','prod2','bppc8-09']
J=[[p,s,300,a,e] for p in P for s in range(2,7) for a,e in V[::1-2*(s%2)]]
json.dump(J,open('jobs_ks.json','w')); print(len(J))
