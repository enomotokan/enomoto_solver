import json,sys
D=[json.loads(l) for l in open(sys.argv[1])]; ok=sum(d.get('ok',0) for _,d in D); ov=[(n,o) for n,d in D for o in d.get('over',[])]
print('問題',len(D),'受け取った解',ok+len(ov),'越え',len(ov),'直った',sum(o[2] for _,o in ov),'磨きの秒の計 %.3f'%sum(o[3] for _,o in ov))
for n,d in D:
    if d.get('over') or d['st'] in('hang','?'): o=d.get('over',[]); print(' ',n,d['st'],'ok',d.get('ok'),'越え',len(o),'直った',sum(x[2] for x in o),'破れの最大 %.2g 直した後 %.2g 秒 %.3f'%(max([x[0] for x in o] or [0]),max([x[1] for x in o] or [0]),sum(x[3] for x in o)))
