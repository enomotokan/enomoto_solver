"""late.py の表 (late2.json) を内側の求解の時計で出し直す: python3 late3.py late2.json。closed_at・受け取り・`finish done` は同じ時計、
全体の秒はちがう時計 (前処理・再スタートの前から)。遅れ = 受け取り − closed_at、片づけ = その後の finish done − 受け取り、時計の差 = 全体の終わり − 最後の finish done"""
import json,re,gzip,sys,collections
R='/home/user/enomoto_solver/'
A=json.load(open(sys.argv[1])); S=collections.defaultdict(lambda:[0,0.0]); rows=[]
for z in A['受け取った (遅れて)']:
    f=R+z[6]; t=(gzip.open(f,'rt',errors='replace') if f.endswith('gz') else open(f,errors='replace')).read()
    fd=[float(x) for x in re.findall(r'MIP: finish done \((\d+\.\d+)s\)',t)]; acc=z[2]; near=[x for x in fd if x>=acc-.05]; cl=min(near)-acc if near else None
    w=next((m for m in re.findall(r'(?m)^MIP: LCGTHREAD: closed at (.*?) \(',t)),None) or ('the tree (thread 0)' if 'CLOSESTOP: the tree was closed' in t else 'other')
    w=re.sub(r'cut round \d+','the cut loop',w); d=acc-z[1]; rows.append((d,z[1],acc,cl,z[3]-max(fd) if fd else None,w,z[5])); S[w][0]+=1; S[w][1]+=max(d,0)
print('走',len(rows),'遅れの和 %.0f'%sum(r[0] for r in rows),'2 秒超',sum(r[0]>2 for r in rows),'| 片づけ 2 秒超',sum((r[3] or 0)>2 for r in rows),'最大',max(r[3] or 0 for r in rows),'| 時計の差の和 %.0f'%sum(r[4] or 0 for r in rows))
print('段ごと (本数, 遅れの和):',{k:(a,round(b)) for k,(a,b) in sorted(S.items(),key=lambda t:-t[1][1])})
for r in sorted(rows,key=lambda r:-r[0])[:25]: print('遅れ %.1f (閉 %.1f 受 %.1f) 片づけ %s 時計の差 %s %s %s'%(*r[:3],*(None if v is None else round(v,1) for v in r[3:5]),*r[5:]))
