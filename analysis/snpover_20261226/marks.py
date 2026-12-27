"""記録に残る超過の警告 (MIP: WARNING: OVERRUN) から、木の終わり (finish done) の後に越えた分を取り出す"""
import re, subprocess, collections
o=subprocess.run(['git','grep','-n','-o','-I','-E',r'OVERRUN [A-Za-z]+ returned [0-9.]+s after the time limit \([0-9.]+s of [0-9.]+s\); marks \[[^]]*\]','FETCH_HEAD','--','../'],capture_output=True,text=True).stdout
S=set(); C=collections.Counter(); rows=[]
for l in o.splitlines():
    m=re.match(r'FETCH_HEAD:(.*?):(\d+):(OVERRUN.*)',l)
    if not m or (m[1],m[2]) in S: continue
    S.add((m[1],m[2])); q=re.search(r'\(([\d.]+)s of ([\d.]+)s\); marks \[(.*)\]',m[3]); t,tl=float(q[1]),float(q[2]); d=re.findall(r'finish done ([\d.]+)',q[3])
    after=t-float(d[-1]) if d else None; C[(t>1.05*tl, 'none' if after is None else 'tail' if after>1 else 'before')]+=1
    if after and after>1: 
        line=subprocess.run(['git','show',f'FETCH_HEAD:analysis/snpover_20261226/../{m[1][3:] if m[1].startswith("../") else m[1]}'],capture_output=True,text=True) if 0 else None
        rows.append((after,t,tl,m[1],m[2]))
print('警告の行',len(S),dict(C))
for r in sorted(rows,reverse=True)[:25]: print('木の後 %.1f 秒 / 全体 %.1f 秒 (上限 %g) %s:%s'%r)
