import json,sys,collections
R=[json.loads(l) for l in open(sys.argv[1])]
for v in ['x1','q1']:
    r=[x for x in R if x['v']==v]
    if not r: continue
    print('==',v,'本数',len(r),'失敗',[(x['p'],x['rc'],x['panic'],x['fail']) for x in r if x['rc'] or x['panic'] or x['fail']])
    for i,n in ((0,'主'),(1,'サブ')):
        print(n,'残した回数',sum(x['kept'][i] for x in r),'still',sum(x['still'][i] for x in r))
    print('主で捨てる問題',sum(1 for x in r if x['kept'][0]+x['still'][0]),'主 kept',sum(1 for x in r if x['kept'][0]),'サブだけ kept',sum(1 for x in r if x['kept'][1] and not x['kept'][0]),'still だけ',sum(1 for x in r if sum(x['still']) and not sum(x['kept'])))
    for x in r:
        if sum(x['kept']): print('  ',x['p'],'kept',x['kept'],'still',x['still'],'再',x['restart'],'磨',x['polish'],x['res'] and (x['res']['st'],round(x['res']['secs'],1)))
