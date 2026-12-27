import ast,sys
D={}
for l in sys.stdin:
    if "{" not in l: print(l.strip()); D and None; continue
    v=l.split()[0]; s=l.split()[2] if " RS " in l else l.split()[1]; d=ast.literal_eval(l[l.index("{"):])
    t=l[:l.index("{")].split()[-1]
    c=D.setdefault((s,t),{}).setdefault(v,{})
    for k,n in d.items():
        k="実行不能" if "実行不能" in k else ("参照なし許容外" if "許容外" in k else k.split()[0]); c[k]=c.get(k,0)+n
for s in D: print(*s,D[s])
