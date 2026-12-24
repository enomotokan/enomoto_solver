import json,sys
D=[json.loads(l) for l in open(sys.argv[1])]; same=[];diff=[];lim=[]
k=lambda r:(r.get('status'),r.get('nodes'),r.get('it'),r.get('obj'))
for n,r in D:
    a,b=r['off'],r['on']
    if a['status']==b['status']=='optimal': (same if k(a)==k(b) else diff).append((n,k(a),k(b)))
    else: lim.append((n,k(a),k(b),r.get('nl'),k(r['off2'])==k(r['on2']) if 'off2' in r else None,k(r.get('off2',{})),k(r.get('on2',{}))))
print('解けた同じ',len(same),'違う',diff)
print('時間切れ',len(lim)); [print(' ',x) for x in lim]
