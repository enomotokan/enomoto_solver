# LCG の専用スレッドの直し (ENOMOTO_T_MIP_LCGTCLK_LATE=1、両腕) を付けた 4T: (a) 残りの 56 本 (jobs_kr4.json と同じ組) (b) waihi の取り直し 種 1〜3
# (c) timok の取り直し 種 1・3 (直しの前のログで、区切り 1 回の走が片腕だけにある種)
import json
E={'ENOMOTO_T_MIP_LCGTCLK_LATE':'1'}
json.dump([[p,s,t,'j'+a[1:],{**e,**E}] for p,s,t,a,e in json.load(open('jobs_kr4.json'))],open('jobs_kj4.json','w'))
V=[('jdef_4T',{'THREADS':'4',**E}),('jkql3h_4T',{'THREADS':'4','ENOMOTO_MIP_OBJUB':'kql3h',**E})]
f=lambda p,t,S:[[p,s,t,a,e] for i,s in enumerate(S) for a,e in V[::1-2*(i%2)]]
json.dump(f('neos-4532248-waihi',900,(1,2,3)),open('jobs_kjw.json','w'))
json.dump(f('neos-4391920-timok',300,(1,3)),open('jobs_kjt.json','w'))
