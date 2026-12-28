# 係数の強化の桁落ちの直し (2d4d39de54) が入った先端での kql3h の確かめ直し: 得の 4 問 + timok、4T、種 1・2、LATE=0 (HEAD5 の依頼、12-28)
import json
V=[('xdef_4T',{'THREADS':'4'}),('xkql3h_4T',{'THREADS':'4','ENOMOTO_MIP_OBJUB':'kql3h'})]
P=[('neos-4359986-taipa',300),('supportcase20',300),('neos-4413714-turia',300),('neos-4391920-timok',300),('neos-4532248-waihi',900)]
J=[[p,s,t,a,e] for s in (1,2) for i,(p,t) in enumerate(P) for a,e in V[::1-2*((i+s)%2)]]
json.dump(J,open('jobs_kx.json','w')); print(len(J))
